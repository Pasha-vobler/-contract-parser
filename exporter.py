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
        """Очистка старых файлов, оставляем только последние N Excel файлов"""
        try:
            # Получаем все Excel файлы, сортируем по дате изменения
            excel_files = sorted(
                glob.glob(str(self.output_dir / "*.xlsx")),
                key=os.path.getmtime,
                reverse=True
            )

            # Удаляем старые файлы если их больше keep_last_n
            if len(excel_files) > self.keep_last_n:
                for old_file in excel_files[self.keep_last_n:]:
                    try:
                        os.remove(old_file)
                        print(f"Удален старый файл: {Path(old_file).name}")
                    except Exception as e:
                        print(f"Не удалось удалить {old_file}: {e}")

        except Exception as e:
            print(f"Ошибка при очистке файлов: {e}")

    def export_contracts(self, contracts: List[Dict], filename: str = None) -> str:
        """Экспорт контрактов в Excel"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"контракты_лекарства_{timestamp}.xlsx"

        filepath = self.output_dir / filename

        # Создаем DataFrame
        df = pd.DataFrame(contracts)

        # Если DataFrame пустой
        if df.empty:
            # Создаем пустой DataFrame с нужными колонками
            columns = [
                'Реестровый номер контракта',
                'Номер контракта',
                'Номер извещения',
                'Заказчик',
                'ИНН заказчика',
                'МНН',
                'Норм.Торг. название',
                'Лекарственная форма',
                'Дозировка',
                'Единица измерения (дозировка)',
                'Количество лекарственных форм в первичной упаковке',
                'Количество первичных упаковок во вторичной упаковке',
                'Количество лекарственных форм во вторичной упаковке',
                'Общее количество по объекту закупки',
                'Цена за единицу измерения',
                'Стоимость позиции',
                'Производитель',
                'Страна происхождения',
                'Наименование поставщика',
                'Дата заключения контракта',
                'Плановая дата окончания исполнения контракта',
                'Ссылка на закупку',
                'Ссылка на контракт'
            ]
            df = pd.DataFrame(columns=columns)

        # Упорядочиваем столбцы
        column_order = [
            'Реестровый номер контракта',
            'Номер контракта',
            'Номер извещения',
            'Заказчик',
            'ИНН заказчика',
            'МНН',
            'Норм.Торг. название',
            'Лекарственная форма',
            'Дозировка',
            'Единица измерения (дозировка)',
            'Количество лекарственных форм в первичной упаковке',
            'Количество первичных упаковок во вторичной упаковке',
            'Количество лекарственных форм во вторичной упаковке',
            'Общее количество по объекту закупки',
            'Цена за единицу измерения',
            'Стоимость позиции',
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
                # Вычисляем ширину
                max_length = 0
                if not df[column].empty:
                    # Максимальная длина в данных
                    max_length = max(df[column].astype(str).apply(len).max(), len(column))
                else:
                    max_length = len(column)

                # Ограничиваем максимальную ширину
                column_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = column_width

        print(f"\n💾 Файл сохранен: {filepath.name}")
        print(f"📊 Записей: {len(df)}")
        print(f"📋 Колонок: {len(df.columns)}")

        return str(filepath)

    def _get_column_letter(self, col_idx: int) -> str:
        """Преобразует номер колонки в букву Excel (1->A, 27->AA)"""
        result = ""
        while col_idx > 0:
            col_idx, remainder = divmod(col_idx - 1, 26)
            result = chr(65 + remainder) + result
        return result