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
        print(f"    Всего таблиц на странице: {len(all_tables)}")

        # 1. Парсим таблицу "Раздел II. Объект закупки"
        purchase_objects = self._parse_purchase_object_table(all_tables)

        # Выведем первые 3 таблицы для отладки
        for i, table in enumerate(all_tables[:3]):
            table_text = table.get_text(strip=True)[:200]
            print(f"    Таблица {i}: {table_text}...")
            if 'Раздел II' in table_text or 'Объект закупки' in table_text:
                print(f"    ✓ Это похоже на таблицу объекта закупки!")

        # 2. Парсим таблицы с лекарствами
        main_table = self._find_table_by_headers(all_tables, ['Международноенепатентованное', 'Торговоенаименование'])
        manufacturer_table = self._find_table_by_headers(all_tables,
                                                         ['Наименованиепроизводителя', 'страныпроизводителя'])
        packaging_table = self._find_table_by_headers(all_tables, ['Количестволекарственныхформ', 'первичныхупаковок'])

        if main_table:
            print("    ✓ Найдена основная таблица с лекарствами")
            main_data = self._parse_main_table(main_table)

            # Объединяем с данными из таблицы объектов закупки
            for i, drug in enumerate(main_data):
                drug_num = drug.get('№ п/п', str(i + 1))

                # Находим соответствующий объект закупки
                purchase_obj = self._find_purchase_object_by_number(purchase_objects, drug_num)
                if purchase_obj:
                    drug.update(purchase_obj)

                # Добавляем данные производителей и упаковки
                if manufacturer_table and packaging_table:
                    manufacturers_data = self._parse_all_manufacturer_rows(manufacturer_table)
                    packaging_data = self._parse_all_packaging_rows(packaging_table)

                    if i < len(manufacturers_data):
                        drug.update(manufacturers_data[i])
                    if i < len(packaging_data):
                        drug.update(packaging_data[i])

                all_drugs_data.append(drug)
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

            # Пропускаем заголовки (первые 2 строки)
            for i in range(2, len(rows)):
                row = rows[i]
                cells = row.find_all(['td', 'th'])
                cell_texts = [cell.get_text(strip=True) for cell in cells]

                if len(cell_texts) < 3 or not cell_texts[0].isdigit():
                    continue  # Пропускаем строки без номера

                drug_data = {
                    '№ п/п': cell_texts[0]  # Сохраняем номер п/п
                }

                # В зависимости от количества колонок
                if len(cell_texts) >= 8:
                    # Полная таблица с лекарствами
                    drug_data['МНН'] = cell_texts[2] if len(cell_texts) > 2 else ''
                    drug_data['Норм.Торг. название'] = cell_texts[3] if len(cell_texts) > 3 else ''
                    drug_data['Лекарственная форма'] = cell_texts[4] if len(cell_texts) > 4 else ''
                    drug_data['Дозировка'] = cell_texts[5] if len(cell_texts) > 5 else ''
                    drug_data['Общее количество по объекту закупки'] = cell_texts[7] if len(cell_texts) > 7 else ''
                elif len(cell_texts) >= 3:
                    # Минимальные данные
                    drug_data['МНН'] = cell_texts[1] if len(cell_texts) > 1 else ''
                    drug_data['Норм.Торг. название'] = cell_texts[2] if len(cell_texts) > 2 else ''

                # Парсим дозировку
                if 'Дозировка' in drug_data and drug_data['Дозировка']:
                    dosage = drug_data['Дозировка']
                    match = re.match(r'(\d+\.?\d*)\s*([мкгл%/]+)', dosage.lower())
                    if match:
                        drug_data['Дозировка'] = match.group(1)
                        drug_data['Единица измерения (дозировка)'] = match.group(2)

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

    def _parse_purchase_object_table(self, all_tables) -> List[Dict[str, str]]:
        """Парсинг таблицы 'Раздел II. Объект закупки'"""
        results = []

        try:
            # Ищем таблицу с заголовком
            for table in all_tables:
                # Проверяем весь текст таблицы
                table_text = table.get_text()

                # Ищем заголовок таблицы
                if 'Раздел II. Объект закупки' in table_text:
                    print("    ✓ Найдена таблица 'Раздел II. Объект закупки' по заголовку")
                    return self._parse_purchase_object_table_content(table)

                # Ищем по структуре (заголовки столбцов)
                headers = table.find_all(['td', 'th'])
                header_text = ' '.join([h.get_text(strip=True) for h in headers])

                if 'Наименование объекта закупки' in header_text and 'Цена за единицу' in header_text:
                    print("    ✓ Найдена таблица 'Объект закупки' по заголовкам столбцов")
                    return self._parse_purchase_object_table_content(table)

            print("    ✗ Таблица 'Объект закупки' не найдена")
            return results

        except Exception as e:
            print(f"    Ошибка при поиске таблицы объекта закупки: {e}")
            return []

    def _parse_purchase_object_table_content(self, table) -> List[Dict[str, str]]:
        """Парсинг содержимого таблицы объекта закупки"""
        results = []

        try:
            rows = table.find_all('tr')

            if len(rows) < 2:
                return results

            print(f"    Всего строк в таблице: {len(rows)}")

            # Находим строку с заголовками (border-table-head)
            header_row_index = -1
            for i, row in enumerate(rows):
                if 'border-table-head' in str(row.get('class', '')):
                    header_row_index = i
                    print(f"    Заголовок найден в индексе: {header_row_index}")
                    break

            if header_row_index == -1:
                print("    ✗ Не найден заголовок таблицы")
                return results

            # Данные начинаются ПОСЛЕ заголовка
            data_start_index = header_row_index + 1

            print(f"    Парсим данные начиная с индекса: {data_start_index}")

            # Парсим строки с данными
            for i in range(data_start_index, len(rows)):
                row = rows[i]
                cells = row.find_all(['td', 'th'])
                cell_texts = [cell.get_text(strip=True) for cell in cells]

                # Пропускаем пустые строки
                if not cell_texts:
                    continue

                # Проверяем на строку "Итого"
                if any('Итого' in text for text in cell_texts):
                    print(f"    Пропускаем строку 'Итого'")
                    continue

                # Отладочная информация
                print(f"    Строка {i}: колонок={len(cell_texts)}")

                # В HTML который вы показывали, структура такая:
                # <td>1</td> - номер п/п
                # <td>ОСИМЕРТИНИБ, ТАБЛЕТКИ...</td> - наименование
                # <td>Товар</td> - тип
                # и т.д.

                if len(cell_texts) >= 2:
                    # Первая ячейка может быть просто номером или содержать больше
                    first_cell = cell_texts[0]

                    # Извлекаем номер п/п
                    item_number = first_cell
                    # Если в ячейке есть текст после номера, берем только цифру
                    match = re.match(r'^(\d+)', first_cell)
                    if match:
                        item_number = match.group(1)

                    print(f"    ✓ Найден объект закупки №{item_number}")

                    # Создаем словарь с данными
                    # Важно: в HTML который вы показывали, было 10 столбцов
                    data = {}

                    # Базовые поля
                    data['№ п/п объекта'] = item_number

                    # Заполняем остальные поля в зависимости от количества ячеек
                    if len(cell_texts) > 1:
                        data['Наименование объекта закупки'] = cell_texts[1]
                    if len(cell_texts) > 2:
                        data['Тип объекта закупки'] = cell_texts[2]
                    if len(cell_texts) > 3:
                        data['Позиции по КТРУ, ОКПД2'] = cell_texts[3]
                    if len(cell_texts) > 4:
                        data['Количество и единица измерения'] = cell_texts[4]
                    if len(cell_texts) > 5:
                        data['Характеристики объекта закупки'] = cell_texts[5]
                    if len(cell_texts) > 6:
                        data['Цена за единицу'] = cell_texts[6]
                    if len(cell_texts) > 7:
                        data['Ставка НДС'] = cell_texts[7]
                    if len(cell_texts) > 8:
                        data['Страна происхождения товара'] = cell_texts[8]
                    if len(cell_texts) > 9:
                        data['Сумма'] = cell_texts[9]

                    # Если ячеек меньше 10, может быть другая структура
                    # Давайте проверим, что у нас в ячейках
                    for idx, text in enumerate(cell_texts):
                        if text:
                            print(f"      Колонка {idx}: '{text[:50]}{'...' if len(text) > 50 else ''}'")

                    # Очищаем данные
                    for key in data:
                        if data[key]:
                            data[key] = ' '.join(data[key].split())

                    results.append(data)
                    print(f"    Данные сохранены: {data.get('Наименование объекта закупки', '')[:50]}...")

            print(f"    Итого найдено объектов закупки: {len(results)}")
            return results

        except Exception as e:
            print(f"    Ошибка при парсинге таблицы объекта закупки: {e}")
            import traceback
            traceback.print_exc()
            return []

    def _find_purchase_object_by_number(self, purchase_objects: List[Dict], number: str) -> Optional[Dict]:
        """Находит объект закупки по номеру п/п"""
        for obj in purchase_objects:
            if obj.get('№ п/п объекта') == number:
                return obj
        return None