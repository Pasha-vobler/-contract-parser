from bs4 import BeautifulSoup
import re
from typing import Dict, Optional, List, Tuple


class ExactTableParser:
    def __init__(self, html_content: str):
        self.soup = BeautifulSoup(html_content, 'html.parser')

    def parse_drug_information(self) -> List[Dict[str, Optional[str]]]:
        """Извлечение точных данных из таблиц"""
        all_drugs_data = []

        # Получаем все таблицы
        all_tables = self.soup.find_all('table')

        # Ищем нужные таблицы
        main_table = self._find_table_by_headers(all_tables, ['Международноенепатентованное', 'Торговоенаименование'])
        manufacturer_table = self._find_table_by_headers(all_tables,
                                                         ['Наименованиепроизводителя', 'страныпроизводителя'])
        packaging_table = self._find_table_by_headers(all_tables, ['Количестволекарственныхформ', 'первичныхупаковок'])

        if main_table:
            print("    ✓ Найдена основная таблица с лекарствами")
            main_data = self._parse_main_table(main_table)

            # Если нашли производителей и упаковку, сопоставляем данные
            if manufacturer_table and packaging_table:
                print("    ✓ Найдены таблицы производителей и упаковки")

                # Парсим все строки из таблиц
                manufacturers_data = self._parse_all_manufacturer_rows(manufacturer_table)
                packaging_data = self._parse_all_packaging_rows(packaging_table)

                # Сопоставляем данные по порядку (предполагаем, что строки идут в том же порядке)
                for i, drug in enumerate(main_data):
                    if i < len(manufacturers_data):
                        drug.update(manufacturers_data[i])
                    if i < len(packaging_data):
                        drug.update(packaging_data[i])

                    all_drugs_data.append(drug)
            else:
                # Если нет связанных таблиц, просто добавляем основные данные
                all_drugs_data.extend(main_data)
        else:
            print("    ✗ Основная таблица не найдена")

        return all_drugs_data

    def _find_table_by_headers(self, tables: List, header_keywords: List[str]) -> Optional:
        """Поиск таблицы по заголовкам"""
        for table in tables:
            table_text = ' '.join([cell.get_text() for cell in table.find_all(['td', 'th'])])

            found_keywords = sum(1 for keyword in header_keywords if keyword in table_text)

            if found_keywords >= len(header_keywords) / 2:
                return table

        return None

    def _parse_main_table(self, table) -> List[Dict[str, str]]:
        """Парсинг основной таблицы с лекарствами"""
        results = []

        try:
            rows = table.find_all('tr')

            if len(rows) < 3:
                return results

            # Первая строка - заголовки
            header_row = rows[0]
            headers = [cell.get_text(strip=True) for cell in header_row.find_all(['td', 'th'])]

            print(f"    Заголовки: {headers}")

            # Определяем индексы нужных колонок
            column_indices = {}
            for i, header in enumerate(headers):
                header_lower = header.lower().replace(' ', '')

                if 'международноенепатентованное' in header_lower or 'химическое наименование' in header_lower:
                    column_indices['mnn'] = i
                elif 'торговоенаименование' in header_lower:
                    column_indices['trade_name'] = i
                elif 'лекарственнаяформа' in header_lower:
                    column_indices['form'] = i
                elif 'дозировка' in header_lower:
                    column_indices['dosage'] = i
                elif 'количество' in header_lower and 'потребительских' in header_lower:
                    column_indices['quantity'] = i

            # Парсим все строки с данными (пропускаем первые 2 строки - заголовки и номера колонок)
            for i in range(2, len(rows)):
                row = rows[i]
                cells = row.find_all(['td', 'th'])
                cell_texts = [cell.get_text(strip=True) for cell in cells]

                if len(cell_texts) < 3 or not cell_texts[0].isdigit():
                    continue  # Пропускаем строки без номера

                drug_data = {}

                # Извлекаем данные по колонкам
                if 'mnn' in column_indices and column_indices['mnn'] < len(cell_texts):
                    drug_data['МНН'] = cell_texts[column_indices['mnn']]

                if 'trade_name' in column_indices and column_indices['trade_name'] < len(cell_texts):
                    drug_data['Норм.Торг. название'] = cell_texts[column_indices['trade_name']]

                if 'form' in column_indices and column_indices['form'] < len(cell_texts):
                    drug_data['Лекарственная форма'] = cell_texts[column_indices['form']]

                if 'dosage' in column_indices and column_indices['dosage'] < len(cell_texts):
                    dosage = cell_texts[column_indices['dosage']]
                    drug_data['Дозировка'] = dosage

                    match = re.match(r'(\d+\.?\d*)\s*([мкгл%/]+)', dosage.lower())
                    if match:
                        drug_data['Дозировка'] = match.group(1)
                        drug_data['Единица измерения (дозировка)'] = match.group(2)

                if 'quantity' in column_indices and column_indices['quantity'] < len(cell_texts):
                    drug_data['Общее количество по объекту закупки'] = cell_texts[column_indices['quantity']]

                if drug_data:
                    results.append(drug_data)

        except Exception as e:
            print(f"    Ошибка при парсинге основной таблицы: {e}")

        return results

    def _parse_all_manufacturer_rows(self, table) -> List[Dict[str, str]]:
        """Парсинг ВСЕХ строк таблицы с производителями"""
        results = []

        try:
            rows = table.find_all('tr')

            if len(rows) < 3:
                return results

            # Первая строка - заголовки
            header_row = rows[0]
            headers = [cell.get_text(strip=True) for cell in header_row.find_all(['td', 'th'])]

            # Определяем индексы колонок
            column_indices = {}
            for i, header in enumerate(headers):
                header_lower = header.lower().replace(' ', '')

                if 'наименованиепроизводителя' in header_lower:
                    column_indices['manufacturer'] = i
                elif 'страныпроизводителя' in header_lower or 'оксм' in header_lower:
                    column_indices['country'] = i

            # Парсим ВСЕ строки с данными
            for i in range(2, len(rows)):
                row = rows[i]
                cells = row.find_all(['td', 'th'])
                cell_texts = [cell.get_text(strip=True) for cell in cells]

                if len(cell_texts) < 3 or not cell_texts[0].isdigit():
                    continue  # Пропускаем строки без номера

                manufacturer_data = {}

                if 'manufacturer' in column_indices and column_indices['manufacturer'] < len(cell_texts):
                    manufacturer_data['Производитель'] = cell_texts[column_indices['manufacturer']]

                if 'country' in column_indices and column_indices['country'] < len(cell_texts):
                    country = cell_texts[column_indices['country']]
                    if '(' in country:
                        country = country.split('(')[0].strip()
                    manufacturer_data['Страна происхождения'] = country

                if manufacturer_data:
                    results.append(manufacturer_data)

        except Exception as e:
            print(f"    Ошибка при парсинге таблицы производителей: {e}")

        return results

    def _parse_all_packaging_rows(self, table) -> List[Dict[str, str]]:
        """Парсинг ВСЕХ строк таблицы с упаковкой"""
        results = []

        try:
            rows = table.find_all('tr')

            if len(rows) < 3:
                return results

            # Первая строка - заголовки
            header_row = rows[0]
            headers = [cell.get_text(strip=True) for cell in header_row.find_all(['td', 'th'])]

            # Определяем индексы колонок
            column_indices = {}
            for i, header in enumerate(headers):
                header_lower = header.lower().replace(' ', '')

                if 'количестволекарственныхформвпервичнойупаковке' in header_lower or '14' in header:
                    column_indices['primary_qty'] = i
                elif 'количествопервичныхупаковоквпотребительскойупаковке' in header_lower or '15' in header:
                    column_indices['secondary_qty'] = i
                elif 'количествопотребительскихединицвпотребительскойупаковке' in header_lower or '16' in header:
                    column_indices['total_secondary'] = i

            # Парсим ВСЕ строки с данными
            for i in range(2, len(rows)):
                row = rows[i]
                cells = row.find_all(['td', 'th'])
                cell_texts = [cell.get_text(strip=True) for cell in cells]

                if len(cell_texts) < 3 or not cell_texts[0].isdigit():
                    continue  # Пропускаем строки без номера

                packaging_data = {}

                if 'primary_qty' in column_indices and column_indices['primary_qty'] < len(cell_texts):
                    packaging_data['Количество лекарственных форм в первичной упаковке'] = cell_texts[
                        column_indices['primary_qty']]

                if 'secondary_qty' in column_indices and column_indices['secondary_qty'] < len(cell_texts):
                    packaging_data['Количество первичных упаковок во вторичной упаковке'] = cell_texts[
                        column_indices['secondary_qty']]

                if 'total_secondary' in column_indices and column_indices['total_secondary'] < len(cell_texts):
                    packaging_data['Количество лекарственных форм во вторичной упаковке'] = cell_texts[
                        column_indices['total_secondary']]

                if packaging_data:
                    results.append(packaging_data)

        except Exception as e:
            print(f"    Ошибка при парсинге таблицы упаковки: {e}")

        return results