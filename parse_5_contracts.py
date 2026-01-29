import asyncio
import aiohttp
from concurrent.futures import ThreadPoolExecutor
import sys

sys.path.append('.')

from client import ProcurementClient
from search_parser import SearchResultsParser
from contract_parser import ContractParser
from exporter import ExcelExporter


class FastParser:
    def __init__(self, max_workers: int = 5):
        self.max_workers = max_workers
        self.client = ProcurementClient(base_delay=5, use_selenium=False)  # Уменьшаем задержку

    async def parse_contracts_fast(self, contracts_to_parse: int = 5):
        """Быстрый парсинг с параллельной обработкой"""
        all_contracts = []

        # Загружаем поисковую страницу
        url = "https://zakupki.gov.ru/epz/contract/search/results.html"
        params = {
            "fz44": "on",
            "contractStageList": "1",
            "subjectDrug": "on",
            "pageNumber": "1",
            "recordsPerPage": "_50"
        }

        print("Загрузка поисковой страницы...")
        html = self.client.get_page(url, params, save_html=False)

        if not html:
            print("Не удалось загрузить страницу")
            return []

        # Парсим ссылки на контракты
        parser = SearchResultsParser(html)
        contracts = parser.get_contract_links()

        print(f"Найдено контрактов: {len(contracts)}")

        # Берем только нужное количество
        contracts_to_process = contracts[:contracts_to_parse]
        print(f"Будем парсить: {len(contracts_to_process)} контрактов")

        # Параллельная обработка контрактов
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            loop = asyncio.get_event_loop()
            tasks = []

            for i, contract_info in enumerate(contracts_to_process, 1):
                task = loop.run_in_executor(
                    executor,
                    self._parse_single_contract,
                    contract_info, i, contracts_to_parse
                )
                tasks.append(task)

            # Ждем завершения всех задач
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Собираем успешные результаты
            for result in results:
                if isinstance(result, dict) and result:
                    all_contracts.append(result)

        return all_contracts

    def _parse_single_contract(self, contract_info, current_num, total):
        """Парсинг одного контракта (выполняется в отдельном потоке)"""
        try:
            registry_num = contract_info.get('registry_number', 'N/A')
            print(f"[{current_num}/{total}] Контракт {registry_num}...")

            # Минимальная задержка
            import time
            time.sleep(2)  # Всего 2 секунды между запросами

            # Загружаем контракт
            contract_html = self.client.get_page(contract_info['contract_url'], save_html=False)

            if not contract_html:
                print(f"  Не удалось загрузить контракт {registry_num}")
                return None

            # Парсим контракт
            contract_parser = ContractParser(contract_html, self.client)
            contract_result = contract_parser.parse_contract()

            parsed_info = contract_result.get('contract_info', {})
            drugs = contract_result.get('drugs', [])

            # Собираем данные
            combined_info = {
                'Реестровый номер контракта': contract_info.get('registry_number') or parsed_info.get(
                    'Реестровый номер контракта', ''),
                'Номер контракта': contract_info.get('contract_number') or parsed_info.get('Номер контракта', ''),
                'Номер извещения': contract_info.get('notice_number') or parsed_info.get('Номер извещения', ''),
                'Заказчик': parsed_info.get('Заказчик', ''),
                'ИНН заказчика': parsed_info.get('ИНН заказчика', ''),
                'Наименование поставщика': parsed_info.get('Наименование поставщика', ''),
                'Дата заключения контракта': parsed_info.get('Дата заключения контракта', ''),
                'Плановая дата окончания исполнения контракта': parsed_info.get(
                    'Плановая дата окончания исполнения контракта', ''),
                'Ссылка на контракт': contract_info.get('contract_url', ''),
            }

            if combined_info.get('Номер извещения'):
                combined_info[
                    'Ссылка на закупку'] = f"https://zakupki.gov.ru/epz/order/notice/view/common-info.html?regNumber={combined_info['Номер извещения']}"

            print(f"  ✓ Успешно. Препаратов: {len(drugs)}")

            return {
                'contract_info': combined_info,
                'drugs': drugs
            }

        except Exception as e:
            print(f"  ✗ Ошибка: {e}")
            return None


async def main():
    print("⚡ БЫСТРЫЙ ПАРСИНГ ГОСЗАКУПОК ⚡")
    print("=" * 40)

    fast_parser = FastParser(max_workers=3)  # 3 параллельных потока

    start_time = asyncio.get_event_loop().time()

    # Парсим 5 контрактов
    all_contracts = await fast_parser.parse_contracts_fast(5)

    end_time = asyncio.get_event_loop().time()
    elapsed_time = end_time - start_time

    # Экспортируем
    if all_contracts:
        exporter = ExcelExporter()
        total_drugs = sum(len(c['drugs']) for c in all_contracts)
        filename = exporter.export_contracts(all_contracts)

        print(f"\n" + "=" * 40)
        print(f"✅ Готово за {elapsed_time:.1f} секунд!")
        print(f"Контрактов: {len(all_contracts)}")
        print(f"Препаратов: {total_drugs}")
        print(f"Скорость: {len(all_contracts) / elapsed_time:.2f} контрактов/сек")
        print(f"Файл: {filename}")
    else:
        print("\n⚠️ Данные не найдены")

    fast_parser.client.close()


if __name__ == "__main__":
    asyncio.run(main())