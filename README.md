# Tłumacz tekstu i mowy w Telegramie

Bot w Pythonie korzysta z aiogram 3, Azure Translator i Azure Speech. Domyślnie rozmawia po polsku. Za pomocą /language można przełączyć menu na angielski lub rosyjski. Język menu jest niezależny od języka nagrania i tłumaczenia.

## Uruchomienie w PyCharm

1. Otwórz katalog z plikiem run.py. Wybierz interpreter Python 3.12 w środowisku wirtualnym.
2. Zainstaluj FFmpeg z obsługą Opus i dodaj go do PATH. Uruchom ponownie terminal PyCharm. Sprawdź poleceniem `ffmpeg -version`.
3. W terminalu projektu uruchom `python -m pip install -r requirements.txt`.
4. Na potrzeby prezentacji uruchom `python demo.py`. Ten wariant działa bez kluczy i internetu. Używa prawdziwego routera i FFmpeg, ale symuluje Telegram i odpowiedzi usług Azure. Nie odtwarza dźwięku.
5. Aby połączyć bota z usługami, skopiuj .env.example jako .env w katalogu projektu. W PowerShell użyj `Copy-Item .env.example .env` tylko wtedy, gdy nie masz jeszcze .env. Zachowaj istniejący plik z kluczami.
6. Uzupełnij konfigurację, uruchom `python run.py` i wyślij /start w prywatnym czacie z botem. Uruchamiaj jedną instancję na token. Bot pobiera wiadomości przez long polling.

| Zmienna | Zastosowanie |
| --- | --- |
| TELEGRAM_BOT_TOKEN | Token od BotFather. Wymagany do pracy z Telegramem. |
| AZURE_TRANSLATE_KEY | Klucz usługi Translator. |
| AZURE_TRANSLATE_REGION | Region zasobu. Dla globalnego Translatora wpisz global lub pozostaw puste. Bot pominie nagłówek regionu. |
| AZURE_TRANSLATE_ENDPOINT | Bazowy adres HTTPS usługi Translator bez końcówki /translate. Domyślnie https://api.cognitive.microsofttranslator.com. |
| AZURE_SPEECH_KEY, AZURE_REGION | Klucz i region usługi Speech, np. westeurope. Używane do rozpoznawania i syntezy mowy. |
| AZURE_HD_VOICES | Opcjonalne głosy MAI-Voice-2.1 w /speak i /dub. Domyślnie wyłączone. |
| AZURE_SPEECH_ENDPOINT | Opcjonalny adres bazowy zasobu do rozpoznawania mowy. Synteza nadal wymaga regionu. |

Działają też starsze nazwy telegram_bot_token, azure_translate_key, azure_translate_region i azure_translate_endpoint. Nie publikuj pliku .env. Przesłane treści trafiają do Telegrama i odpowiednich usług Azure. Korzystanie z tych usług może wiązać się z opłatami.

## Menu i polecenia

| Polecenie | Działanie |
| --- | --- |
| /translate | Wybierz język docelowy i wpisz tekst. Translator sam rozpozna język źródłowy. |
| /listen | Wybierz język mówcy i wyślij nagranie. Bot zwróci transkrypcję. |
| /audio | Wybierz język nagrania oraz język docelowy. Bot zwróci transkrypcję i tłumaczenie. |
| /speak | Wybierz język i głos lektora, a następnie wpisz tekst. Bot wyśle wiadomość głosową. |
| /dub | Wybierz język nagrania, język tłumaczenia i głos lektora. Wyślij nagranie, aby otrzymać oba teksty i wiadomość głosową. |
| /language | Zmień język menu. |
| /start, /cancel | Wróć do menu głównego. Polecenie nie cofnie żądania, które już trafiło do Azure. |
| /help, /show, /links | Wyświetl pomoc, profil lub linki. |

### Jak porównać głosy

Wybierz /speak i „Polski”. Naciśnij „▶ Agnieszka”, a potem „▶ Zofia”. Usłyszysz tę samą krótką wypowiedź z pytaniem. Aby odczytać własny tekst, wybierz imię bez ▶. W /dub próbka jest w języku tłumaczenia. Próbki, odczyt tekstu i tłumaczenia trafiają do czatu jako wiadomości głosowe przez [sendVoice](https://core.telegram.org/bots/api#sendvoice). Bot zachowuje MP3 mono 24 kHz, 160 kb/s bez ponownego kodowania. Dzięki temu nowe nagrania nie trafiają do kolejki odtwarzacza muzyki. Odtwarzaniem kolejnych wiadomości głosowych steruje aplikacja Telegram.

Do polskich głosów dołączyła Agnieszka, a do rosyjskich Dariya. Aby dodać głosy HD, sprawdź [dostępność MAI-Voice-2.1](https://learn.microsoft.com/azure/ai-services/speech-service/mai-voices) i [cennik Azure Speech](https://azure.microsoft.com/pricing/details/speech/) dla swojego zasobu. Ustaw `AZURE_HD_VOICES=true` w pliku .env i uruchom bota ponownie. W menu najpierw pojawią się głosy HD, a pod nimi standardowe. W /dub listę głosów określa język tłumaczenia.

| Język odczytu | Pierwsze dwa głosy HD | Pozostałe głosy HD |
| --- | --- | --- |
| Polski | Harper, Grant | — |
| Rosyjski | Masha, Lev | — |
| Angielski (USA) | Olivia, Ethan | Harper, Grant |
| Niemiecki | Mia, Klaus | Harper, Grant |

Bot pozostawia dobór intonacji modelowi. Podczas odsłuchu zwróć uwagę na pauzy i brzmienie pytania na końcu próbki.

Pierwsza synteza próbki dla danego głosu i języka może być płatna. Bot przechowuje gotową próbkę w pamięci do restartu. Każdy odsłuch wlicza się do limitu użytkownika. Bot nie przechowuje w tej pamięci tekstów ani nagrań użytkowników. Jeśli głos jest niedostępny, możesz wybrać inny bez automatycznego ponowienia płatnej syntezy.

### Przykład prezentacji

Wybierz „Przetłumacz i odczytaj”, „Angielski”, „Polski” i „Zofia”. Nagraj zdanie „The meeting starts at ten.”. Sprawdź transkrypcję, polski przekład i wiadomość głosową z tłumaczeniem. W demonstracji offline przykładowy przekład brzmi „Spotkanie zaczyna się o dziesiątej.”. Rzeczywista odpowiedź Azure może się różnić.

## Zakres działania

- Bot obsługuje nagrania i syntezę w językach polskim, angielskim, niemieckim i rosyjskim. Tłumaczenie tekstowe ma też cztery dodatkowe języki docelowe – ukraiński, hiszpański, francuski i włoski.
- Wyślij krótką wypowiedź jako wiadomość głosową lub plik audio do 60 sekund i 8 MB. FFmpeg konwertuje dźwięk do WAV PCM 16 kHz mono. Interfejs krótkich nagrań może zakończyć rozpoznawanie po dłuższej ciszy.
- Maksymalna długość tekstu do syntezy to 3000 znaków. Gdy przekład przekracza ten limit, bot wyświetla go w całości bez nagrania.
- Limit na użytkownika wynosi 10 prób przetwarzania na minutę. Nawigacja nie zużywa limitu.
- Bot przetwarza audio w pamięci. Nie zapisuje nagrań na dysku. Zmiana języka i stan rozmowy pozostają w pamięci procesu do restartu. Wiadomości mogą pozostać w historii Telegrama.

## Testy

Uruchom `python -m unittest discover -v`. Testy wymagają FFmpeg i zależności z requirements.txt. Sprawdzają przebieg rozmowy, obsługę błędów, niezależność czatów, format żądań i konwersję OGG/Opus. Testy zastępują połączenia zewnętrzne odpowiedziami testowymi.

Po konfiguracji wykonaj także próbę w Telegramie z prawdziwym nagraniem. Sprawdź polskie znaki i przetestuj /cancel w trakcie wyboru głosu. Wygeneruj dwie różne wypowiedzi. Odtwórz najnowszą i sprawdź, czy po jej zakończeniu Telegram nie wraca do poprzedniego utworu.
