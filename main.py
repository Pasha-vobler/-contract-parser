from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse
from typing import Optional
import asyncio
from pathlib import Path
import json

from client import ProcurementClient
from search_parser import SearchResultsParser
from contract_parser import ContractParser
from exporter import ExcelExporter
from models import PharmacyContract

app = FastAPI(title="Парсер контрактов госзакупок")


class ParserService:
    def __init__(self, use_selenium: bool = True):
        self.client = ProcurementClient(use_selenium=use_selenium)
        self.exporter = ExcelExporter()
        self.is_running = False

    async def parse_all_contracts(self, max_pages: Optional[int] = None, test_mode: bool = False):
        """Основная функция парсинга всех контрактов"""
        if self.is_running:
            return {"status": "already_running"}

        self.is_running = True
        all_contracts = []

        try:
            # Начальная страница с фильтрами
            base_url = "https://zakupki.gov.ru/epz/contract/search/results.html"
            params = {
                "morphology": "on",
                "fz44": "on",
                "contractStageList_1": "on",
                "contractStageList": "1",
                "selectedContractDataChanges": "ANY",
                "budgetLevelsIdNameHidden": "{}",
                "countryRegIdNameHidden": "{}",
                "subjectDrug": "on",
                "drugZnvlp": "on",
                "sortBy": "UPDATE_DATE",
                "pageNumber": "1",
                "sortDirection": "false",
                "recordsPerPage": "_50" if not test_mode else "_10",
                "showLotsInfoHidden": "false"
            }

            current_page = 1
            next_page_url = f"{base_url}?{'&'.join([f'{k}={v}' for k, v in params.items()])}"

            while next_page_url and (max_pages is None or current_page <= max_pages):
                print(f"\n[Страница {current_page}] Загрузка страницы...")

                # Получаем страницу (БЕЗ сохранения HTML)
                html = await asyncio.to_thread(self.client.get_page, next_page_url, None, False)

                if not html:
                    print(f"Не удалось получить страницу {current_page}")
                    break

                print(f"Получено {len(html)} символов")

                # Парсим результаты
                parser = SearchResultsParser(html)

                # Получаем ссылки на контракты
                search_results = parser.get_contract_links()
                print(f"Найдено контрактов: {len(search_results)}")

                if test_mode and search_results:
                    # В тестовом режиме берем только первый контракт
                    search_results = search_results[:1]
                    print(f"Тестовый режим: обрабатываем 1 контракт")

                # Парсим каждый контракт
                for search_info in search_results:
                    try:
                        registry_num = search_info.get('registry_number', 'N/A')
                        print(f"  Контракт {registry_num}...")

                        # Задержка между запросами
                        delay = self.client.get_random_delay()
                        await asyncio.sleep(delay)

                        # Получаем страницу контракта (БЕЗ сохранения HTML)
                        contract_html = await asyncio.to_thread(
                            self.client.get_page,
                            search_info['contract_url'],
                            None,
                            False
                        )

                        if not contract_html:
                            print(f"    Не удалось загрузить")
                            continue

                        # Парсим контракт
                        contract_parser = ContractParser(contract_html, self.client)
                        contract_result = contract_parser.parse_contract()

                        # Получаем информацию о контракте и препаратах
                        parsed_contract_info = contract_result.get('contract_info', {})
                        drugs = contract_result.get('drugs', [])
                        print(f"    Номер из парсера: '{parsed_contract_info.get('Номер контракта')}'")
                        print(f"    Номер из поиска: '{search_info.get('contract_number')}'")

                        # Создаем объединенную информацию о контракте
                        combined_contract_info = {
                            # Данные из парсера контракта
                            'Реестровый номер контракта': parsed_contract_info.get('Реестровый номер контракта', ''),
                            'Номер контракта': parsed_contract_info.get('Номер контракта', ''),
                            'Номер извещения': parsed_contract_info.get('Номер извещения', ''),
                            'Заказчик': parsed_contract_info.get('Заказчик', ''),
                            'ИНН заказчика': parsed_contract_info.get('ИНН заказчика', ''),
                            'Наименование поставщика': parsed_contract_info.get('Наименование поставщика', ''),
                            'Дата заключения контракта': parsed_contract_info.get('Дата заключения контракта', ''),
                            'Плановая дата окончания исполнения контракта': parsed_contract_info.get(
                                'Плановая дата окончания исполнения контракта', ''),

                            # Данные из поиска (приоритет если есть в поиске)
                            'Ссылка на контракт': search_info.get('contract_url', ''),
                        }

                        # Перезаписываем данные из поиска если они есть
                        if search_info.get('registry_number'):
                            combined_contract_info['Реестровый номер контракта'] = search_info['registry_number']
                        if search_info.get('notice_number'):
                            combined_contract_info['Номер извещения'] = search_info['notice_number']

                        # Добавляем ссылку на закупку если есть номер извещения
                        if combined_contract_info.get('Номер извещения'):
                            combined_contract_info[
                                'Ссылка на закупку'] = f"https://zakupki.gov.ru/epz/order/notice/view/common-info.html?regNumber={combined_contract_info['Номер извещения']}"

                        # Создаем структурированные данные
                        structured_contract = {
                            'contract_info': combined_contract_info,
                            'drugs': drugs
                        }

                        # Добавляем в общий список
                        all_contracts.append(structured_contract)

                        print(f"    ✓ Успешно. Найдено препаратов: {len(drugs)}")

                    except Exception as e:
                        print(f"    ✗ Ошибка: {e}")
                        import traceback
                        traceback.print_exc()
                        continue

                # Получаем следующую страницу
                next_page_url = parser.get_next_page_url(next_page_url)
                if next_page_url:
                    print(f"Следующая страница найдена")

                current_page += 1

                if not next_page_url or (test_mode and current_page > 1):
                    print("Завершение парсинга")
                    break

            # Подсчитываем общее количество препаратов
            total_drugs = sum(len(contract['drugs']) for contract in all_contracts)

            # Экспортируем в Excel (главный результат!)
            if all_contracts:
                filename = self.exporter.export_contracts(all_contracts)
                print(f"\n✅ Готово!")
                print(f"📊 Контрактов: {len(all_contracts)}")
                print(f"💊 Препаратов: {total_drugs}")
                print(f"📁 Файл: {filename}")

                return {
                    "status": "completed",
                    "file": filename,
                    "contract_count": len(all_contracts),
                    "drug_count": total_drugs,
                    "message": f"Обработано {len(all_contracts)} контрактов, {total_drugs} препаратов"
                }
            else:
                print("\n⚠️ Контракты не найдены")
                return {"status": "completed", "message": "Контракты не найдены"}

        except Exception as e:
            print(f"\n❌ Критическая ошибка: {e}")
            import traceback
            traceback.print_exc()
            return {"status": "error", "message": str(e)}
        finally:
            self.is_running = False
            # Закрываем Selenium если использовался
            self.client.close()


parser_service = ParserService(use_selenium=True)


@app.on_event("shutdown")
async def shutdown_event():
    """Очистка при завершении"""
    parser_service.client.close()


@app.get("/")
async def root():
    return {
        "message": "Парсер контрактов госзакупок лекарственных препаратов",
        "version": "2.0",
        "features": "Только Excel, без HTML файлов",
        "endpoints": {
            "start_parsing": "POST /parse",
            "test_parsing": "POST /parse/test",
            "status": "GET /status",
            "download": "GET /download/{filename}",
            "clean": "POST /clean - очистить старые файлы"
        }
    }


@app.post("/parse")
async def start_parsing(
        background_tasks: BackgroundTasks,
        max_pages: Optional[int] = None
):
    """Запуск полного парсинга"""
    if parser_service.is_running:
        raise HTTPException(status_code=400, detail="Парсинг уже запущен")

    background_tasks.add_task(parser_service.parse_all_contracts, max_pages)
    return {"status": "started", "message": "Полный парсинг запущен в фоновом режиме"}


@app.post("/parse/test")
async def test_parsing(background_tasks: BackgroundTasks):
    """Тестовый парсинг (1 страница, 1 контракт)"""
    if parser_service.is_running:
        raise HTTPException(status_code=400, detail="Парсинг уже запущен")

    background_tasks.add_task(parser_service.parse_all_contracts, max_pages=1, test_mode=True)
    return {"status": "started", "message": "Тестовый парсинг запущен"}


@app.get("/status")
async def get_status():
    return {
        "is_running": parser_service.is_running,
        "service": "active"
    }


@app.get("/download/{filename}")
async def download_file(filename: str):
    filepath = Path("output") / filename
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="Файл не найден")

    return FileResponse(
        path=filepath,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.post("/clean")
async def clean_old_files():
    """Очистка старых файлов"""
    import os
    import glob

    # Удаляем старые HTML файлы
    html_files = glob.glob("output/*.html") + glob.glob("output/*.txt")

    deleted = []
    for file in html_files:
        try:
            os.remove(file)
            deleted.append(file)
        except:
            pass

    # Оставляем только последние 5 Excel файлов
    excel_files = sorted(glob.glob("output/*.xlsx"), key=os.path.getmtime, reverse=True)

    if len(excel_files) > 5:
        for old_file in excel_files[5:]:
            try:
                os.remove(old_file)
                deleted.append(old_file)
            except:
                pass

    return {
        "status": "cleaned",
        "deleted_files": deleted,
        "message": f"Удалено {len(deleted)} файлов"
    }


if __name__ == "__main__":
    import uvicorn

    print("=" * 60)
    print("Парсер госзакупок лекарственных препаратов")
    print("Версия: 2.0 - только Excel, без HTML файлов")
    print("=" * 60)
    print("Сервер запускается...")

    # Создаем папку output если нет
    Path("output").mkdir(exist_ok=True)

    uvicorn.run(app, host="0.0.0.0", port=8000)