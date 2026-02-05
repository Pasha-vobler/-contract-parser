import pandas as pd
from typing import List, Dict
from pathlib import Path
from datetime import datetime
import os
import glob


class ExcelExporter:
    def __init__(self, output_dir: str = "output", keep_last_n: int = 5):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.keep_last_n = keep_last_n

        # Автоматически чистим старые файлы при инициализации
        self._clean_old_files()

    def _clean_old_files(self):
        """Очистка старых файлов"""
        try:
            excel_files = sorted(
                glob.glob(str(self.output_dir / "*.xlsx")),
                key=os.path.getmtime,
                reverse=True
            )

            if len(excel_files) > self.keep_last_n:
                for old_file in excel_files[self.keep_last_n:]:
                    try:
                        os.remove(old_file)
                        print(f"Удален старый файл: {Path(old_file).name}")
                    except Exception as e:
                        print(f"Не удалось удалить {old_file}: {e}")

        except Exception as e:
            print(f"Ошибка при очистке файлов: {e}")

    def export_contracts(self, contracts_data: List[Dict]) -> str:
        """Экспорт контрактов в Excel с поддержкой структурированных данных"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"контракты_лекарства_{timestamp}.xlsx"
        filepath = self.output_dir / filename

        # Преобразуем структурированные данные в плоский формат
        flat_data = self._flatten_contracts_data(contracts_data)

        if not flat_data:
            print("Нет данных для экспорта")
            return ""

        # Создаем DataFrame
        df = pd.DataFrame(flat_data)

        # Определяем порядок колонок
        column_order = [
            'Реестровый номер контракта',
            'Номер контракта',
            'Номер извещения',
            'Заказчик',
            'ИНН заказчика',

            # Данные из таблицы объекта закупки
            'Наименование объекта закупки',
            'Тип объекта закупки',
            'Позиции по КТРУ, ОКПД2',
            'Количество и единица измерения',
            'Характеристики объекта закупки',
            'Цена за единицу',
            'Ставка НДС',
            'Страна происхождения товара',
            'Сумма',

            # Данные о препаратах
            'МНН',
            'Норм.Торг. название',
            'Лекарственная форма',
            'Дозировка',
            'Единица измерения (дозировка)',
            'Количество лекарственных форм в первичной упаковке',
            'Количество первичных упаковок во вторичной упаковке',
            'Количество лекарственных форм во вторичной упаковке',
            'Общее количество по объекту закупки',
            'Производитель',
            'Страна происхождения',
            'Наименование поставщика',
            'Дата заключения контракта',
            'Плановая дата окончания исполнения контракта',
            'Ссылка на закупку',
            'Ссылка на контракт'
        ]

        # Создаем упорядоченный список существующих колонок
        existing_columns = [col for col in column_order if col in df.columns]
        other_columns = [col for col in df.columns if col not in column_order]

        df = df[existing_columns + other_columns]

        # Записываем в Excel
        with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Контракты', index=False)

            # Настраиваем ширину столбцов
            worksheet = writer.sheets['Контракты']
            for i, column in enumerate(df.columns, 1):
                column_letter = self._get_column_letter(i)
                max_length = 0
                if not df[column].empty:
                    max_length = max(df[column].astype(str).apply(len).max(), len(column))
                else:
                    max_length = len(column)

                column_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = column_width

        print(f"\n💾 Файл сохранен: {filepath.name}")
        print(f"📊 Записей: {len(df)}")
        print(f"📋 Колонок: {len(df.columns)}")

        return str(filepath)

    def _flatten_contracts_data(self, contracts_data: List[Dict]) -> List[Dict]:
        """Преобразует структурированные данные контрактов в плоский формат"""
        flat_data = []

        for contract_item in contracts_data:
            # Проверяем структуру данных
            if isinstance(contract_item, dict):
                if 'contract_info' in contract_item and 'drugs' in contract_item:
                    # Новая структура: contract_info + drugs
                    contract_info = contract_item['contract_info']
                    drugs = contract_item['drugs']

                    if not drugs:
                        # Если нет препаратов, добавляем строку только с информацией о контракте
                        flat_data.append(contract_info)
                    else:
                        # Добавляем строку для каждого препарата
                        for drug in drugs:
                            row = contract_info.copy()
                            row.update(drug)
                            flat_data.append(row)
                else:
                    # Старая структура: плоский словарь
                    flat_data.append(contract_item)

        return flat_data

    def _get_column_letter(self, col_idx: int) -> str:
        """Преобразует номер колонки в букву Excel"""
        result = ""
        while col_idx > 0:
            col_idx, remainder = divmod(col_idx - 1, 26)
            result = chr(65 + remainder) + result
        return result