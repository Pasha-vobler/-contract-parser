from bs4 import BeautifulSoup
import re
from typing import Optional, Dict
from datetime import datetime


class ContractParser:
    def __init__(self, html_content: str):
        self.soup = BeautifulSoup(html_content, 'html.parser')

    def parse_contract(self) -> Dict[str, Optional[str]]:
        """Основной метод парсинга контракта"""
        data = {}

        # Извлекаем данные из различных секций
        data.update(self._parse_main_info())
        data.update(self._parse_customer_info())
        data.update(self._parse_supplier_info())
        data.update(self._parse_drug_info())
        data.update(self._parse_dates())

        return data

    def _parse_main_info(self) -> Dict[str, Optional[str]]:
        """Парсинг основной информации"""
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
                    # Извлекаем номер из ссылки или текста
                    href = link.get('href', '')
                    number_match = re.search(r'regNumber=(\d+)', href)
                    if number_match:
                        data['Номер извещения'] = number_match.group(1)
                    else:
                        data['Номер извещения'] = link.text.strip()

        return data

    def _parse_customer_info(self) -> Dict[str, Optional[str]]:
        """Парсинг информации о заказчике"""
        data = {}

        # Наименование заказчика
        customer_elem = self.soup.find('span', string=re.compile(r'Полное наименование заказчика', re.I))
        if customer_elem:
            customer_section = customer_elem.find_parent('section')
            if customer_section:
                link = customer_section.find('a')
                if link:
                    data['Заказчик'] = link.text.strip()

        # ИНН заказчика
        inn_elem = self.soup.find('span', string=re.compile(r'ИНН', re.I))
        if inn_elem:
            inn_section = inn_elem.find_parent('section')
            if inn_section:
                info_elem = inn_section.find('span', class_='section__info')
                if info_elem:
                    data['ИНН заказчика'] = info_elem.text.strip()

        return data

    def _parse_supplier_info(self) -> Dict[str, Optional[str]]:
        """Парсинг информации о поставщике"""
        data = {}

        # Ищем таблицу с поставщиками
        supplier_table = self.soup.find('table', class_=lambda x: x and 'tableBlock' in x)
        if supplier_table:
            # Ищем строки с данными
            rows = supplier_table.find_all('tr')[1:]  # Пропускаем заголовок
            for row in rows:
                first_col = row.find('td', class_='tableBlock__col_first')
                if first_col:
                    # Извлекаем наименование
                    name_tag = first_col.find('a') or first_col
                    if name_tag:
                        data['Наименование поставщика'] = name_tag.get_text(strip=True).split('(')[0].strip()

        return data

    def _parse_drug_info(self) -> Dict[str, Optional[str]]:
        """Парсинг информации о лекарственном препарате"""
        data = {}

        # Ищем раздел с объектами закупки
        objects_section = self.soup.find('div', string=re.compile(r'Объекты закупки', re.I))
        if objects_section:
            parent = objects_section.find_parent('div', class_='cardMainInfo__section')
            if parent:
                content = parent.find('div', class_='cardMainInfo__content')
                if content:
                    drug_text = content.get_text(strip=True)
                    data['МНН'] = drug_text

        # Ищем таблицы с детальной информацией о препарате
        # (Нужно будет доработать на основе конкретной структуры)

        return data

    def _parse_dates(self) -> Dict[str, Optional[str]]:
        """Парсинг дат"""
        data = {}

        # Дата заключения контракта
        date_elem = self.soup.find('span', string=re.compile(r'Дата заключения контракта', re.I))
        if date_elem:
            date_section = date_elem.find_parent('section')
            if date_section:
                info_elem = date_section.find('span', class_='section__info')
                if info_elem:
                    date_str = info_elem.text.strip().split()[0]
                    # Пытаемся преобразовать дату
                    try:
                        # Преобразуем в формат ГГГГ-ММ-ДД
                        date_obj = datetime.strptime(date_str, '%d.%m.%Y')
                        data['Дата заключения контракта'] = date_obj.strftime('%Y-%m-%d')
                    except ValueError:
                        # Если не получается, оставляем как есть
                        data['Дата заключения контракта'] = date_str

        # Аналогично для даты окончания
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