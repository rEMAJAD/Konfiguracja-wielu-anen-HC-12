# System pomiarowy (Raspberry Pi + Pico + DHT11)
## Opis
Prosty system rozproszony do pomiaru temperatury i wilgotności. Centrala (Raspberry Pi) komunikuje się ze stacjami (Pico) przez UART w modelu token passing.
## Struktura
- `receiver.py` – centrala (UART, logika, alarmy)
- `transmitter.py` – stacja (pomiar DHT11, odpowiedzi)
## Protokół
**Token (centrala → stacja):**
`TK:<ID>;SEQ:<n>`
**Dane (stacja → centrala):**
`DT:<ID>;SEQ:<n>;T:<temp>;H:<hum>;CS:<xor>`
- checksum: XOR ASCII z części bazowej ramki
- odpowiedź tylko dla zgodnego `ID` i `SEQ`
## Funkcjonalność
- cykliczne odpytywanie stacji
- walidacja danych (checksum)
- alarm:
  - temperatura > 28°C
  - wilgotność > 70%
- sygnalizacja:
  - LED – poprawna komunikacja
  - buzzer – aktywny alarm
- autorestart:
  - po N poprawnych pomiarach
  - przy braku odpowiedzi
## Wymagania
- Raspberry Pi (GPIO, UART)
- Raspberry Pi Pico (MicroPython)
- DHT11
- LED, buzzer
- połączenie UART (TX/RX/GND)
## Uruchomienie
**Centrala:**
```bash
python3 receiver.py
