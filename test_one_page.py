import asyncio
import aiohttp
from concurrent.futures import ThreadPoolExecutor
import time
from typing import List, Dict
import sys

sys.path.append('.')

from client import ProcurementClient
from search_parser import SearchResultsParser
from contract_parser import ContractParser
from exporter import ExcelExporter


class MultiPageParser:
    def __init__(self, max_workers: int = 5):
        self.max_workers = max_workers
        self.client = ProcurementClient(base_delay=2, use_selenium=False)  # Минимальная задержка

    async def parse_multiple_pages(self, start_page: int = 1, pages_count: int = 20,
                                   contracts_per_page: int = 5):
        """Парсинг множества страниц с параллельной обработкой"""
        print(f"⚡ ПАРСИНГ {pages_count} СТРАНИЦ")
        print("=" * 60)

        all_contracts = []
        total_start_time = time.time()

        try:
            # Собираем контракты со всех страниц
            all_search_results = []

            print(f"\n📄 Загрузка поисковых страниц (1-{pages_count})...")

            # Параллельная загрузка страниц поиска
            search_pages = await self._load_search_pages_parallel(
                start_page, pages_count
            )

            # Парсим ссылки со всех страниц
            for page_num, html in enumerate(search_pages, start_page):
                if html:
                    parser = SearchResultsParser(html)
                    contracts = parser.get_contract_links()

                    # Ограничиваем количество контрактов на странице
                    contracts = contracts[:contracts_per_page]

                    # Добавляем информацию о странице
                    for contract in contracts:
                        contract['source_page'] = page_num

                    all_search_results.extend(contracts)

                    print(f"  Страница {page_num}: {len(contracts)} контрактов")

            total_contracts = len(all_search_results)
            print(f"\n✅ Всего контрактов: {total_contracts}")

            if not all_search_results:
                print("❌ Контракты не найдены")
                return []

            # БЫСТРЫЙ ПАРАЛЛЕЛЬНЫЙ ПАРСИНГ всех контрактов
            print(f"\n🚀 Параллельный парсинг {total_contracts} контрактов...")
            print(f"   Рабочих потоков: {self.max_workers}")

            parsed_contracts = await self._parse_contracts_parallel(
                all_search_results, self.max_workers
            )

            total_time = time.time() - total_start_time

            print(f"\n📊 ИТОГИ:")
            print(f"   Страниц: {pages_count}")
            print(f"   Контрактов найдено: {total_contracts}")
            print(f"   Контрактов обработано: {len(parsed_contracts)}")
            print(f"   Общее время: {total_time:.1f} сек")
            print(f"   Скорость: {len(parsed_contracts) / total_time:.2f} контрактов/сек")

            return parsed_contracts

        except Exception as e:
            print(f"❌ Ошибка: {e}")
            import traceback
            traceback.print_exc()
            return []

    async def _load_search_pages_parallel(self, start_page: int, pages_count: int) -> List[str]:
        """Параллельная загрузка поисковых страниц"""
        pages = []

        with ThreadPoolExecutor(max_workers=3) as executor:
            loop = asyncio.get_event_loop()
            tasks = []

            for page_num in range(start_page, start_page + pages_count):
                task = loop.run_in_executor(
                    executor,
                    self._load_single_search_page,
                    page_num
                )
                tasks.append(task)

            # Ждем все страницы
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for i, result in enumerate(results):
                if isinstance(result, str):
                    pages.append(result)
                else:
                    print(f"  Страница {start_page + i}: ошибка загрузки")
                    pages.append(None)

        return pages

    def _load_single_search_page(self, page_num: int) -> str:
        """Загрузка одной поисковой страницы"""
        try:
            url = "https://zakupki.gov.ru/epz/contract/search/results.html"
            params = {
                "fz44": "on",
                "contractStageList": "1",
                "subjectDrug": "on",
                "pageNumber": str(page_num),
                "recordsPerPage": "_10",  # По 10 на странице
                "sortBy": "UPDATE_DATE",
                "sortDirection": "false"
            }

            return self.client.get_page(url, params, save_html=False)
        except:
            return None

    async def _parse_contracts_parallel(self, contracts: List[Dict], max_workers: int) -> List[Dict]:
        """Параллельный парсинг контрактов"""
        results = []

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            loop = asyncio.get_event_loop()
            tasks = []

            for i, contract_info in enumerate(contracts, 1):
                task = loop.run_in_executor(
                    executor,
                    self._parse_single_contract_fast,
                    contract_info, i, len(contracts)
                )
                tasks.append(task)

            # Ждем завершения ВСЕХ
            print("   Ожидание завершения всех контрактов...")
            all_results = await asyncio.gather(*tasks, return_exceptions=True)

            # Собираем успешные
            successful = 0
            for result in all_results:
                if isinstance(result, dict) and result:
                    results.append(result)
                    successful += 1

            print(f"   Успешно обработано: {successful}/{len(contracts)}")

        return results

    def _parse_single_contract_fast(self, contract_info: Dict, current_num: int, total: int) -> Dict:
        """Быстрый парсинг одного контракта"""
        try:
            registry_num = contract_info.get('registry_number', f'contract_{current_num}')
            page_num = contract_info.get('source_page', '?')

            if current_num % 5 == 0:
                print(f"  [{current_num}/{total}] Страница {page_num}: {registry_num}")

            time.sleep(1.5)

            contract_html = self.client.get_page(
                contract_info['contract_url'],
                save_html=False
            )

            if not contract_html:
                return None

            # Парсим
            contract_parser = ContractParser(contract_html, self.client)
            contract_result = contract_parser.parse_contract()

            parsed_info = contract_result.get('contract_info', {})
            drugs = contract_result.get('drugs', [])

            # ЛОГИРУЕМ для отладки
            print(f"    Из парсера: номер контракта = '{parsed_info.get('Номер контракта')}'")
            print(f"    Из search_info: номер контракта = '{contract_info.get('contract_number')}'")

            # Формируем данные - ИСПРАВЛЕНО:
            final_info = {
                'Реестровый номер контракта': contract_info.get('registry_number') or parsed_info.get(
                    'Реестровый номер контракта', ''),
                'Номер контракта': parsed_info.get('Номер контракта', ''),  # ТОЛЬКО из парсера, не из search_info
                'Номер извещения': parsed_info.get('Номер извещения') or contract_info.get('notice_number', ''),
                'Заказчик': parsed_info.get('Заказчик', ''),
                'ИНН заказчика': parsed_info.get('ИНН заказчика', ''),
                'Наименование поставщика': parsed_info.get('Наименование поставщика', ''),
                'Дата заключения контракта': parsed_info.get('Дата заключения контракта', ''),
                'Плановая дата окончания исполнения контракта': parsed_info.get(
                    'Плановая дата окончания исполнения контракта', ''),
                'Ссылка на контракт': contract_info.get('contract_url', ''),
                'Источник (страница)': str(page_num),
            }

            # Ссылка на закупку
            if final_info.get('Номер извещения'):
                final_info[
                    'Ссылка на закупку'] = f"https://zakupki.gov.ru/epz/order/notice/view/common-info.html?regNumber={final_info['Номер извещения']}"

            return {
                'contract_info': final_info,
                'drugs': drugs
            }

        except Exception as e:
            if current_num % 10 == 0:
                print(f"  [{current_num}] ❌ Ошибка: {str(e)[:50]}...")
            return None


async def main():
    print("=" * 60)
    print("🚀 МАССОВЫЙ ПАРСИНГ 20 СТРАНИЦ ГОСЗАКУПОК")
    print("=" * 60)

    # НАСТРОЙКИ
    START_PAGE = 1  # С какой страницы начинать
    PAGES_COUNT = 5  # Сколько страниц парсить
    CONTRACTS_PER_PAGE = 10  # Контрактов на странице
    WORKERS = 5  # Параллельных потоков

    print(f"Настройки парсинга:")
    print(f"  Страницы: {START_PAGE}-{START_PAGE + PAGES_COUNT - 1}")
    print(f"  Контрактов на странице: {CONTRACTS_PER_PAGE}")
    print(f"  Максимум контрактов: {PAGES_COUNT * CONTRACTS_PER_PAGE}")
    print(f"  Рабочих потоков: {WORKERS}")
    print()

    # Создаем парсер
    parser = MultiPageParser(max_workers=WORKERS)

    # Запускаем парсинг
    start_time = time.time()
    all_contracts = await parser.parse_multiple_pages(
        start_page=START_PAGE,
        pages_count=PAGES_COUNT,
        contracts_per_page=CONTRACTS_PER_PAGE
    )

    # ЭКСПОРТ
    if all_contracts:
        print(f"\n💾 Экспорт в Excel...")

        exporter = ExcelExporter()
        total_drugs = sum(len(c['drugs']) for c in all_contracts)

        filename = exporter.export_contracts(all_contracts)

        total_time = time.time() - start_time

        print(f"\n🎉 ФИНАЛЬНЫЕ РЕЗУЛЬТАТЫ:")
        print(f"   Файл: {filename}")
        print(f"   Страниц обработано: {PAGES_COUNT}")
        print(f"   Контрактов: {len(all_contracts)}")
        print(f"   Препаратов: {total_drugs}")
        print(f"   Общее время: {total_time:.1f} сек")
        print(f"   Средняя скорость: {len(all_contracts) / total_time:.2f} контрактов/сек")

        # Статистика
        with_links = sum(1 for c in all_contracts
                         if c['contract_info'].get('Ссылка на закупку'))
        print(f"   Контрактов с ссылкой на закупку: {with_links}/{len(all_contracts)}")

        # Статистика по страницам
        print(f"\n📊 РАСПРЕДЕЛЕНИЕ ПО СТРАНИЦАМ:")
        page_stats = {}
        for contract in all_contracts:
            page = contract['contract_info'].get('Источник (страница)', '?')
            page_stats[page] = page_stats.get(page, 0) + 1

        for page in sorted(page_stats.keys()):
            print(f"   Страница {page}: {page_stats[page]} контрактов")

    else:
        print("\n⚠️ Нет данных для экспорта")

    parser.client.close()
    print("\n" + "=" * 60)
    print("Готово! 🎯")


if __name__ == "__main__":
    # Запускаем
    asyncio.run(main())