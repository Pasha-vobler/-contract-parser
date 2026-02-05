from bs4 import BeautifulSoup
import re
from typing import Optional, Dict, List
from datetime import datetime
import requests
from fake_useragent import UserAgent


class ContractParser:
    def __init__(self, html_content: str, client=None):  # <-- Здесь 2 параметра
        self.soup = BeautifulSoup(html_content, 'html.parser')
        self.client = client
        self.ua = UserAgent() if not client else client.ua

    def parse_contract(self) -> Dict:
        """Основной метод парсинга контракта - возвращает словарь с данными контракта и списком препаратов"""
        data = {}

        # Извлекаем общие данные контракта из карточки
        contract_data = self._parse_contract_info()

        # Извлекаем данные о препаратах и дополнительную информацию из печатной формы
        drugs_data, print_form_contract_info = self._get_drugs_from_print_form()

        # Обновляем данные контракта информацией из печатной формы (приоритет)
        if print_form_contract_info:
            contract_data.update(print_form_contract_info)

        # Если нет препаратов из печатной формы, пробуем из основной страницы
        if not drugs_data:
            drug_data = self._parse_drug_info_from_main()
            if drug_data:
                drugs_data = [drug_data]

        # Структурируем результат
        result = {
            'contract_info': contract_data,
            'drugs': drugs_data if drugs_data else []
        }

        print(f"    Найдено препаратов: {len(result['drugs'])}")
        print(f"    Номер контракта: {contract_data.get('Номер контракта', 'не найден')}")

        return result

    def _parse_contract_info(self) -> Dict[str, Optional[str]]:
        """Парсинг общей информации о контракте"""
        data = {}

        # Реестровый номер
        registry_elem = self.soup.find('span', string=re.compile(r'Реестровый номер контракта'))
        if registry_elem:
            registry_section = registry_elem.find_parent('section')
            if registry_section:
                info_elem = registry_section.find('span', class_='section__info')
                if info_elem:
                    data['Реестровый номер контракта'] = info_elem.text.strip()

        # Номер контракта
        contract_elem = self.soup.find('span', string=re.compile(r'Номер контракта', re.I))
        if contract_elem:
            contract_section = contract_elem.find_parent('section')
            if contract_section:
                info_elem = contract_section.find('span', class_='section__info')
                if info_elem:
                    data['Номер контракта'] = info_elem.text.strip()

        # Номер извещения
        notice_elem = self.soup.find('span', string=re.compile(r'Номер извещения', re.I))
        if notice_elem:
            notice_section = notice_elem.find_parent('section')
            if notice_section:
                link = notice_section.find('a')
                if link:
                    href = link.get('href', '')
                    number_match = re.search(r'regNumber=(\d+)', href)
                    if number_match:
                        data['Номер извещения'] = number_match.group(1)
                    else:
                        data['Номер извещения'] = link.text.strip()

        # Заказчик
        customer_elem = self.soup.find('span', string=re.compile(r'Полное наименование заказчика', re.I))
        if customer_elem:
            customer_section = customer_elem.find_parent('section')
            if customer_section:
                link = customer_section.find('a')
                if link:
                    data['Заказчик'] = link.text.strip()
                else:
                    info_elem = customer_section.find('span', class_='section__info')
                    if info_elem:
                        data['Заказчик'] = info_elem.text.strip()

        # ИНН заказчика
        inn_elem = self.soup.find('span', string=re.compile(r'ИНН', re.I))
        if inn_elem:
            inn_section = inn_elem.find_parent('section')
            if inn_section:
                info_elem = inn_section.find('span', class_='section__info')
                if info_elem:
                    data['ИНН заказчика'] = info_elem.text.strip()

        # Поставщик
        supplier_table = self.soup.find('table', class_=lambda x: x and 'tableBlock' in x)
        if supplier_table:
            rows = supplier_table.find_all('tr')[1:]
            for row in rows:
                cells = row.find_all('td')
                if len(cells) >= 2:
                    name_cell = cells[0]
                    name_tag = name_cell.find('a') or name_cell
                    if name_tag:
                        data['Наименование поставщика'] = name_tag.get_text(strip=True).split('(')[0].strip()
                        break

        # Даты
        date_elem = self.soup.find('span', string=re.compile(r'Дата заключения контракта', re.I))
        if date_elem:
            date_section = date_elem.find_parent('section')
            if date_section:
                info_elem = date_section.find('span', class_='section__info')
                if info_elem:
                    date_str = info_elem.text.strip().split()[0]
                    try:
                        date_obj = datetime.strptime(date_str, '%d.%m.%Y')
                        data['Дата заключения контракта'] = date_obj.strftime('%Y-%m-%d')
                    except ValueError:
                        data['Дата заключения контракта'] = date_str

        end_date_elem = self.soup.find('span', string=re.compile(r'Дата окончания исполнения контракта', re.I))
        if end_date_elem:
            end_date_section = end_date_elem.find_parent('section')
            if end_date_section:
                info_elem = end_date_section.find('span', class_='section__info')
                if info_elem:
                    date_str = info_elem.text.strip().split()[0]
                    try:
                        date_obj = datetime.strptime(date_str, '%d.%m.%Y')
                        data['Плановая дата окончания исполнения контракта'] = date_obj.strftime('%Y-%m-%d')
                    except ValueError:
                        data['Плановая дата окончания исполнения контракта'] = date_str

        return data

    def _parse_contract_date_from_print_form(self, print_form_html: str) -> Optional[str]:
        """Парсинг даты заключения контракта из печатной формы"""
        try:
            soup = BeautifulSoup(print_form_html, 'html.parser')

            # Ищем "Дата заключения контракта"
            for td in soup.find_all('td', class_=lambda x: x and 'right-pad' in x):
                if 'Дата заключения контракта' in td.get_text():
                    next_td = td.find_next('td', class_=lambda x: x and 'col-border' in x)
                    if next_td:
                        date_str = next_td.get_text(strip=True)
                        if date_str:
                            # Конвертируем формат даты из DD.MM.YYYY в YYYY-MM-DD
                            try:
                                from datetime import datetime
                                date_obj = datetime.strptime(date_str, '%d.%m.%Y')
                                return date_obj.strftime('%Y-%m-%d')
                            except ValueError:
                                return date_str

            return None
        except Exception as e:
            print(f"    Ошибка при парсинге даты контракта: {e}")
            return None

    def _parse_contract_number_from_print_form(self, print_form_html: str) -> Optional[str]:
        """Парсинг номера контракта из печатной формы"""
        try:
            soup = BeautifulSoup(print_form_html, 'html.parser')

            # Ищем "Номер контракта" в печатной форме
            # Структура HTML: <td class="right-pad">Номер контракта</td><td class="col-border ">25ЭЗК-336</td>
            all_td = soup.find_all('td')

            for i, td in enumerate(all_td):
                if td.get_text(strip=True) == 'Номер контракта' and i + 1 < len(all_td):
                    next_td = all_td[i + 1]
                    contract_number = next_td.get_text(strip=True)
                    if contract_number:
                        print(f"    Найден номер контракта в печатной форме: {contract_number}")
                        return contract_number

            # Альтернативный поиск
            for td in soup.find_all('td', class_=lambda x: x and 'right-pad' in x):
                if 'Номер контракта' in td.get_text():
                    # Ищем следующий td с классом col-border
                    next_td = td.find_next('td', class_=lambda x: x and 'col-border' in x)
                    if next_td:
                        contract_number = next_td.get_text(strip=True)
                        if contract_number:
                            print(f"    Найден номер контракта (альт): {contract_number}")
                            return contract_number

            print("    Номер контракта в печатной форме не найден")
            return None
        except Exception as e:
            print(f"    Ошибка при парсинге номера контракта: {e}")
            return None

    def _parse_drug_info_from_main(self) -> Dict[str, Optional[str]]:
        """Парсинг информации о лекарственном препарате из основной страницы"""
        data = {}

        objects_section = self.soup.find('div', string=re.compile(r'Объекты закупки', re.I))
        if objects_section:
            parent = objects_section.find_parent('div', class_='cardMainInfo__section')
            if parent:
                content = parent.find('div', class_='cardMainInfo__content')
                if content:
                    tables = content.find_all('table')
                    for table in tables:
                        rows = table.find_all('tr')
                        for row in rows:
                            cells = row.find_all('td')
                            if len(cells) >= 2:
                                header = cells[0].get_text(strip=True).lower()
                                value = cells[1].get_text(strip=True)

                                if 'мнн' in header:
                                    data['МНН'] = value
                                elif 'наименование' in header and 'препарат' in header:
                                    data['МНН'] = value

        return data

    def _get_drugs_from_print_form(self) -> tuple[List[Dict[str, str]], Dict[str, Optional[str]]]:
        """Получение списка препаратов и информации о контракте из печатной формы"""
        drugs = []
        contract_info_from_print = {}

        try:
            # Находим ссылку на печатную форму
            print_form_link = self.soup.find('a', href=re.compile(r'/printForm/view\.html'))
            if not print_form_link:
                print("    Ссылка на печатную форму не найдена")
                return drugs, contract_info_from_print

            href = print_form_link.get('href', '')
            if not href:
                return drugs, contract_info_from_print

            # Формируем полный URL
            if href.startswith('/'):
                print_form_url = f"https://zakupki.gov.ru{href}"
            else:
                print_form_url = href

            print(f"    Загружаем печатную форму: {print_form_url}")

            # Загружаем печатную форму
            if self.client:
                print_form_html = self.client.get_page(print_form_url, save_html=False, use_selenium=False)
            else:
                headers = {'User-Agent': self.ua.random}
                response = requests.get(print_form_url, headers=headers, timeout=30)
                print_form_html = response.text

            if print_form_html:
                # Парсим препараты
                from exact_table_parser import ExactTableParser
                parser = ExactTableParser(print_form_html)
                drugs = parser.parse_drug_information()

                # Парсим номер контракта из печатной формы
                contract_number = self._parse_contract_number_from_print_form(print_form_html)
                if contract_number:
                    contract_info_from_print['Номер контракта'] = contract_number

                    # Также можно получить другие данные из печатной формы
                    # Например, дату заключения контракта
                    contract_date = self._parse_contract_date_from_print_form(print_form_html)
                    if contract_date:
                        contract_info_from_print['Дата заключения контракта'] = contract_date

        except Exception as e:
            print(f"    Ошибка при получении печатной формы: {e}")

        return drugs, contract_info_from_print