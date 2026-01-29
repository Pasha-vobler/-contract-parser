import time
import random
from typing import Optional
import requests
from fake_useragent import UserAgent
from tenacity import retry, stop_after_attempt, wait_exponential

# Для Selenium
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import TimeoutException


class ProcurementClient:
    def __init__(self, base_delay: int = 10, timeout: int = 30, use_selenium: bool = False):
        self.base_url = "https://zakupki.gov.ru"
        self.session = requests.Session()
        self.ua = UserAgent()
        self.base_delay = base_delay
        self.timeout = timeout
        self.use_selenium = use_selenium
        self.save_html = False  # Флаг для сохранения HTML

        # Инициализируем Selenium если нужно
        self.driver = None
        if use_selenium:
            self._init_selenium()

        # Базовые заголовки
        self.session.headers.update({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'ru-RU,ru;q=0.8,en-US;q=0.5,en;q=0.3',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })

    def _init_selenium(self):
        """Инициализация Selenium WebDriver"""
        try:
            chrome_options = Options()
            chrome_options.add_argument("--headless")  # Без GUI
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument(f"user-agent={self.ua.random}")

            # Отключаем автоматическое управление
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)

            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)

            # Скрываем факт использования автоматизации
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

            print("Selenium WebDriver инициализирован")

        except Exception as e:
            print(f"Ошибка инициализации Selenium: {e}")
            self.driver = None

    def get_random_delay(self) -> float:
        """Случайная задержка с учетом crawl-delay"""
        return self.base_delay + random.uniform(2, 4)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    # В методе get_page класса ProcurementClient
    def get_page(self, url: str, params: Optional[dict] = None, save_html: bool = False, use_selenium: bool = None) -> \
    Optional[str]:
        """Получение страницы с обработкой ошибок"""
        # Для печатных форм обычно не нужен Selenium
        if use_selenium is None:
            use_selenium = self.use_selenium and '/printForm/' not in url

        if use_selenium and self.driver:
            return self._get_page_with_selenium(url, params, save_html)
        else:
            return self._get_page_with_requests(url, params, save_html)

    def _get_page_with_requests(self, url: str, params: Optional[dict] = None, save_html: bool = False) -> Optional[
        str]:
        """Получение через requests (для статических страниц)"""
        try:
            headers = {
                'User-Agent': self.ua.random,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'ru-RU,ru;q=0.8,en-US;q=0.5,en;q=0.3',
            }

            response = self.session.get(
                url,
                params=params,
                headers=headers,
                timeout=self.timeout,
                verify=True
            )
            response.raise_for_status()

            html = response.text

            # Сохраняем только если явно указано
            if save_html:
                import os
                os.makedirs("output", exist_ok=True)
                filename = f"output/debug_{hash(url) % 1000}.html"
                with open(filename, "w", encoding="utf-8") as f:
                    f.write(html)
                print(f"Сохранен HTML: {filename}")

            return html

        except requests.exceptions.RequestException as e:
            print(f"Ошибка при запросе {url}: {e}")
            if hasattr(e.response, 'status_code'):
                if e.response.status_code == 429:  # Too Many Requests
                    time.sleep(300)
            raise
        except Exception as e:
            print(f"Неожиданная ошибка: {e}")
            raise

    def _get_page_with_selenium(self, url: str, params: Optional[dict] = None, save_html: bool = False) -> Optional[
        str]:
        """Получение через Selenium (для динамических страниц)"""
        if not self.driver:
            print("Selenium driver не инициализирован")
            return None

        try:
            # Формируем полный URL
            from urllib.parse import urlencode
            if params:
                full_url = f"{url}?{urlencode(params)}"
            else:
                full_url = url

            print(f"Загрузка: {full_url[:100]}...")

            self.driver.get(full_url)

            # Ждем загрузки страницы
            wait = WebDriverWait(self.driver, 30)

            try:
                wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
                time.sleep(2)  # Даем время для JS
            except TimeoutException:
                print("Таймаут ожидания элементов")

            # Получаем HTML после выполнения JS
            html = self.driver.page_source

            # Сохраняем только если явно указано
            if save_html:
                import os
                os.makedirs("output", exist_ok=True)
                filename = f"output/selenium_{hash(url) % 1000}.html"
                with open(filename, "w", encoding="utf-8") as f:
                    f.write(html)
                print(f"Сохранен HTML: {filename}")

            return html

        except Exception as e:
            print(f"Ошибка Selenium: {e}")
            return None

    def close(self):
        """Закрытие ресурсов"""
        if self.driver:
            self.driver.quit()

    def get_absolute_url(self, relative_url: str) -> str:
        """Получение абсолютного URL"""
        if relative_url.startswith('http'):
            return relative_url
        return f"{self.base_url}{relative_url}"