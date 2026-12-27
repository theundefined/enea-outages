# Enea Outages - Biblioteka Python

Prosta biblioteka Python do pobierania informacji o przerwach w dostawie prądu ze strony Enea Operator.

## Instalacja

```bash
pip install enea-outages
```

## Gdy strona Enei jest niedostępna

W czasie prac serwisowych strona Enei zwraca planszę z kodem HTTP 200. Każda metoda pobierająca dane
zgłasza wtedy `UnexpectedPageError`; pusta lista jest zwracana tylko dla właściwej strony wyłączeń.
Problemy z siecią i kody błędów HTTP nadal zgłaszają wyjątki `httpx`.

```python
from enea_outages import UnexpectedPageError

try:
    outages = client.get_outages_for_department("Poznań")
except UnexpectedPageError as err:
    print(f"Dane o wyłączeniach są niedostępne: {err}")
```

**Zmiana zachowania:** wcześniejsze wersje (do 0.6.1) zwracały w tej sytuacji pustą listę lub słownik.

CLI wypisuje błąd na stderr i kończy się kodem 1.

## Użycie (Python)

```python
from enea_outages.client import EneaOutagesClient
from enea_outages.models import OutageType

# Inicjalizacja klienta synchronicznego
client = EneaOutagesClient()

# Pobierz listę dostępnych oddziałów
departments = client.get_available_departments()
print(f"Dostępne oddziały: {departments}")

# Pobierz wszystkie planowane wyłączenia dla oddziału "Poznań"
planned_outages = client.get_outages_for_department("Poznań", outage_type=OutageType.PLANNED)
print(f"Znaleziono {len(planned_outages)} planowanych wyłączeń w Poznaniu.")

# Zawęź wyszukiwanie do rejonu (id podrejonu), miejscowości i/lub ulicy
narrowed_outages = client.get_outages_for_department(
    "Poznań",
    outage_type=OutageType.PLANNED,
    area="12",  # Opalenica
    city="Poznań",
    street="Kwiatowa",
)
print(f"Znaleziono {len(narrowed_outages)} planowanych wyłączeń dla podanej lokalizacji.")

# Pobierz wszystkie nieplanowane wyłączenia dla konkretnego adresu w "Szczecinie"
unplanned_outages = client.get_outages_for_address(
    address="Wojska Polskiego",
    department="Szczecin",
    outage_type=OutageType.UNPLANNED
)
print(f"Znaleziono {len(unplanned_outages)} nieplanowanych wyłączeń dla podanego adresu.")

if unplanned_outages:
    outage = unplanned_outages[0]
    print(
        f"Przykład -> Obszar: {outage.region}, "
        f"Opis: {outage.description}, "
        f"Czas zakończenia: {outage.end_time}"
    )
```

### Wyłączenia odwołane i usunięte awarie

Biblioteka zwraca wszystkie wpisy ze strony, także te już odwołane. Do ich odfiltrowania służą pola
`Outage` (domyślnie `False`):

```python
active = [o for o in planned_outages if not o.cancelled and not o.resolved]
```

- `cancelled` - planowane wyłączenie z dopiskiem „WYŁĄCZENIE ODWOŁANE”,
- `resolved` - awaria z dopiskiem „awaria usunięta”.

### Wpisy, których nie udało się odczytać

Wpis z nieznanym formatem daty jest pomijany i zapisywany w logu jako ostrzeżenie.
`client.last_skipped_count` podaje, ile wpisów pominęło ostatnie wywołanie, więc można odróżnić
„brak wyłączeń” od „wyłączenie, którego nie udało się odczytać”:

```python
if client.last_skipped_count:
    print(f"Nie odczytano wpisów: {client.last_skipped_count}")
```

Licznik dotyczy całej pobranej strony, także po `get_outages_for_address()`.

## Użycie (CLI)

Biblioteka udostępnia również interfejs wiersza poleceń (CLI) do szybkiego sprawdzania.

```bash
# Wyświetl wszystkie dostępne oddziały
enea-outages --list-departments

# Pobierz nieplanowane wyłączenia dla konkretnego oddziału
enea-outages --department "Poznań" --type unplanned

# Pobierz planowane wyłączenia dla konkretnego adresu w oddziale
enea-outages --department "Szczecin" --address "Wojska Polskiego" --type planned
```

Wpisy odwołane i usunięte awarie mają na liście linię `*** WYŁĄCZENIE ODWOŁANE ***` / `*** AWARIA USUNIĘTA ***`,
a gdy części wpisów nie udało się odczytać, wypisywane jest ostrzeżenie.

---

*Ten projekt został stworzony z pomocą narzędzi AI (Google Gemini). Mimo że kod został zweryfikowany, prosimy o używanie go ze standardową ostrożnością.*
