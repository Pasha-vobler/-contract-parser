# analyze_page.py
import re
from bs4 import BeautifulSoup


def analyze_html():
    with open("output/page_1.html", "r", encoding="utf-8") as f:
        html = f.read()

    print(f"Размер файла: {len(html)} символов")

    soup = BeautifulSoup(html, 'html.parser')

    # 1. Проверяем структуру
    print("\n1. Основная структура:")
    print(f"   Title: {soup.title.text if soup.title else 'Нет'}")
    print(f"   Body существует: {bool(soup.body)}")

    # 2. Ищем таблицы
    tables = soup.find_all('table')
    print(f"\n2. Таблиц: {len(tables)}")
    for i, table in enumerate(tables[:5]):
        rows = table.find_all('tr')
        print(f"   Таблица {i + 1}: {len(rows)} строк")

    # 3. Ищем div'ы с классами
    divs = soup.find_all('div')
    print(f"\n3. Всего div'ов: {len(divs)}")

    # Собираем уникальные классы
    div_classes = set()
    for div in divs[:100]:  # Первые 100
        if div.get('class'):
            div_classes.update(div['class'])

    print(f"   Уникальных классов div'ов: {len(div_classes)}")
    print(f"   Примеры классов: {list(div_classes)[:20]}")

    # 4. Ищем контракты по разным селекторам
    print("\n4. Поиск контрактов по разным селекторам:")

    selectors = [
        {'name': 'registry-entry', 'selector': '.registry-entry'},
        {'name': 'search-registry', 'selector': '.search-registry-entry-block'},
        {'name': 'data-table', 'selector': 'table[data-table]'},
        {'name': 'contract links', 'selector': 'a[href*="/contract/"]'},
        {'name': 'reestrNumber links', 'selector': 'a[href*="reestrNumber="]'},
        {'name': 'contractCard links', 'selector': 'a[href*="contractCard"]'},
        {'name': 'tr with data', 'selector': 'tr[data-id]'},
        {'name': 'div with data-id', 'selector': 'div[data-id]'},
    ]

    for sel in selectors:
        elements = soup.select(sel['selector'])
        print(f"   {sel['name']}: {len(elements)} элементов")
        if elements and len(elements) > 0:
            # Показываем первый элемент
            first = elements[0]
            preview = first.get_text(strip=True)[:100]
            print(f"     Пример: {preview}")
            if hasattr(first, 'get') and first.get('href'):
                print(f"     Ссылка: {first.get('href')}")

    # 5. Ищем JSON данные (возможно данные в скриптах)
    print("\n5. Поиск JSON данных в скриптах:")
    scripts = soup.find_all('script')

    for i, script in enumerate(scripts):
        if script.string:
            content = script.string
            # Ищем JSON
            json_patterns = [
                r'var\s+data\s*=\s*(\{.*?\});',
                r'window\.data\s*=\s*(\{.*?\});',
                r'"items"\s*:\s*\[',
                r'"contracts"\s*:\s*\[',
                r'"records"\s*:\s*\[',
            ]

            for pattern in json_patterns:
                if re.search(pattern, content, re.DOTALL):
                    print(f"   Скрипт {i + 1} содержит JSON-подобные данные")
                    # Показываем кусочек
                    match = re.search(r'(\{.*?\})', content, re.DOTALL)
                    if match:
                        json_str = match.group(1)
                        print(f"     Образец: {json_str[:200]}...")
                    break

    # 6. Сохраняем все ссылки
    print("\n6. Все ссылки на странице:")
    links = soup.find_all('a', href=True)
    print(f"   Всего ссылок: {len(links)}")

    # Группируем ссылки
    link_categories = {
        'contract': [],
        'notice': [],
        'order': [],
        'organization': [],
        'other': []
    }

    for link in links:
        href = link['href']
        text = link.get_text(strip=True)[:50]

        if '/contract/' in href:
            link_categories['contract'].append((text, href))
        elif '/order/notice/' in href:
            link_categories['notice'].append((text, href))
        elif '/order/' in href:
            link_categories['order'].append((text, href))
        elif '/organization/' in href:
            link_categories['organization'].append((text, href))
        else:
            link_categories['other'].append((text, href))

    for category, items in link_categories.items():
        print(f"   {category}: {len(items)}")
        if items:
            for text, href in items[:3]:  # Показываем первые 3
                print(f"     - {text} -> {href}")
            if len(items) > 3:
                print(f"     ... и еще {len(items) - 3}")

    # 7. Сохраняем анализ в файл
    with open("output/page_analysis.txt", "w", encoding="utf-8") as f:
        f.write("АНАЛИЗ СТРАНИЦЫ ПОИСКА\n")
        f.write("=" * 50 + "\n")
        f.write(f"Размер: {len(html)} символов\n")
        f.write(f"Title: {soup.title.text if soup.title else 'Нет'}\n\n")

        f.write("ВСЕ ССЫЛКИ НА КОНТРАКТЫ:\n")
        for text, href in link_categories['contract']:
            f.write(f"- {text}\n  {href}\n")

        f.write("\nПОЛНЫЙ HTML (первые 5000 символов):\n")
        f.write(str(soup)[:5000])


if __name__ == "__main__":
    analyze_html()