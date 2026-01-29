from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class PharmacyContract(BaseModel):
    # Основная информация
    registry_number: str = Field(..., alias="Реестровый номер контракта")
    contract_number: Optional[str] = Field(None, alias="Номер контракта")
    notice_number: Optional[str] = Field(None, alias="Номер извещения")

    # Заказчик
    customer_name: str = Field(..., alias="Заказчик")
    customer_inn: Optional[str] = Field(None, alias="ИНН заказчика")

    # Лекарственный препарат
    mnn: Optional[str] = Field(None, alias="МНН")
    trade_name: Optional[str] = Field(None, alias="Норм.Торг. название")
    dosage_form: Optional[str] = Field(None, alias="Лекарственная форма")
    dosage: Optional[str] = Field(None, alias="Дозировка")
    dosage_unit: Optional[str] = Field(None, alias="Единица измерения (дозировка)")

    # Упаковка
    primary_package_qty: Optional[str] = Field(None, alias="Количество лекарственных форм в первичной упаковке")
    secondary_package_qty: Optional[str] = Field(None, alias="Количество первичных упаковок во вторичной упаковке")
    total_secondary_qty: Optional[str] = Field(None, alias="Количество лекарственных форм во вторичной упаковке")
    total_qty: Optional[str] = Field(None, alias="Общее количество по объекту закупки")

    # Цены
    unit_price: Optional[str] = Field(None, alias="Цена за единицу измерения")
    position_cost: Optional[str] = Field(None, alias="Стоимость позиции")

    # Производитель
    manufacturer: Optional[str] = Field(None, alias="Производитель")
    country_of_origin: Optional[str] = Field(None, alias="Страна происхождения")

    # Поставщик
    supplier_name: Optional[str] = Field(None, alias="Наименование поставщика")

    # Даты (храним как строки для простоты)
    contract_date: Optional[str] = Field(None, alias="Дата заключения контракта")
    planned_end_date: Optional[str] = Field(None, alias="Плановая дата окончания исполнения контракта")

    # Ссылки
    purchase_link: Optional[str] = Field(None, alias="Ссылка на закупку")
    contract_link: str = Field(..., alias="Ссылка на контракт")

    class Config:
        # В pydantic 1.x используется эта конфигурация
        allow_population_by_field_name = True
        anystr_strip_whitespace = True
