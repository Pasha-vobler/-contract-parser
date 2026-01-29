from bs4 import BeautifulSoup
import re
from typing import List, Dict, Optional
from urllib.parse import urljoin, urlparse, parse_qs


class SearchResultsParser:
    def __init__(self, html_content: str, base_url: str = "https://zakupki.gov.ru"):
        self.soup = BeautifulSoup(html_content, 'html.parser')
        self.base_url = base_url

    def get_contract_links(self) -> List[Dict[str, str]]:
        """Получение ссылок на контракты с текущей страницы"""
        contracts = []

        print(f"\nПоиск контрактов на странице...")

        # Ищем ВСЕ ссылки
        all_links = self.soup.find_all('a', href=True)
        print(f"Всего ссылок на странице: {len(all_links)}")

        # Собираем уникальные ссылки на контракты
        seen_urls = set()

        for link in all_links:
            href = link['href']

            # Проверяем, это ссылка на контракт?
            if '/contract/contractCard/common-info.html' in href:
                # Полный URL
                if href.startswith('/'):
                    full_url = f"https://zakupki.gov.ru{href}"
                else:
                    full_url = href

                if full_url in seen_urls:
                    continue

                seen_urls.add(full_url)

                # Извлекаем реестровый номер
                registry_number = None
                match = re.search(r'reestrNumber=(\d+)', href)
                if match:
                    registry_number = match.group(1)

                # Ищем номер контракта в тексте ссылки
                contract_number = None
                link_text = link.get_text(strip=True)
                if link_text and link_text.startswith('№'):
                    # Извлекаем номер после №
                    num_match = re.search(r'№\s*(\S+)', link_text)
                    if num_match:
                        contract_number = num_match.group(1).strip()

                # Ищем номер извещения (может быть в соседних ссылках)
                notice_number = None

                contracts.append({
                    'registry_number': registry_number,
                    'contract_url': full_url,
                    'notice_number': notice_number,
                    'contract_number': contract_number
                })

                print(f"  Найден контракт: {registry_number} - {contract_number}")

        print(f"Итого найдено контрактов: {len(contracts)}")

        # Если не нашли, пробуем другой подход
        if not contracts:
            print("Пробуем альтернативный поиск...")
            contracts = self._find_contracts_alternative()

        return contracts

    def _find_contracts_alternative(self) -> List[Dict[str, str]]:
        """Альтернативный поиск контрактов"""
        contracts = []

        # Ищем по регулярным выражениям во всем HTML
        html_str = str(self.soup)

        # Ищем паттерны ссылок на контракты
        pattern = r'/epz/contract/contractCard/common-info\.html\?reestrNumber=(\d+)'
        matches = re.findall(pattern, html_str)

        for registry_number in set(matches):  # Уникальные номера
            full_url = f"https://zakupki.gov.ru/epz/contract/contractCard/common-info.html?reestrNumber={registry_number}"

            contracts.append({
                'registry_number': registry_number,
                'contract_url': full_url,
                'notice_number': None,
                'contract_number': None
            })

        print(f"Альтернативный поиск: найдено {len(contracts)} контрактов")
        return contracts

    def get_next_page_url(self, current_url: str) -> Optional[str]:
        """Получение URL следующей страницы"""
        # Ищем кнопку "Следующая"
        next_buttons = [
            ('a', 'Следующая'),
            ('a', 'Далее'),
            ('a', 'Next'),
            ('button', 'Следующая'),
            ('button', 'Далее'),
            ('li', 'Следующая'),
            ('span', 'Следующая'),
        ]

        for tag_name, text in next_buttons:
            elements = self.soup.find_all(tag_name, string=re.compile(text, re.I))
            for element in elements:
                if element.name == 'a' and element.get('href'):
                    return urljoin(current_url, element['href'])
                # Проверяем родительские ссылки
                parent_link = element.find_parent('a')
                if parent_link and parent_link.get('href'):
                    return urljoin(current_url, parent_link['href'])

        # Ищем по пагинации
        pagination = self.soup.find(['div', 'nav', 'ul'], class_=lambda x: x and 'pagination' in str(x).lower())
        if pagination:
            # Ищем активную страницу
            active_page = pagination.find(class_=lambda x: x and 'active' in str(x))
            if active_page:
                # Пытаемся найти следующую
                next_elem = active_page.find_next_sibling()
                if next_elem and next_elem.name == 'a':
                    return urljoin(current_url, next_elem.get('href', ''))

        # Увеличиваем номер страницы в URL
        parsed = urlparse(current_url)
        query = parse_qs(parsed.query)

        if 'pageNumber' in query:
            current_page = int(query['pageNumber'][0])
            query['pageNumber'][0] = str(current_page + 1)

            new_query = '&'.join([f"{k}={v[0]}" for k, v in query.items()])
            return f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{new_query}"

        return None