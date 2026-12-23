# Clawd (Duszek)

![Clawd w różnych strojach: chodzi, tańczy, skacze, czaruje, pracuje przy laptopie, śpi, strzela konfetti i pokazuje znak zapytania](img/clawd.gif)

Pomarańczowy pikselowy stworek na pulpit Windows. Chodzi po ekranie i po wszystkich monitorach, siada na górnych krawędziach okien i jeździ razem z nimi. Można go rzucać myszką. Kiedy pracuje Claude Code, siada bokiem i stuka w laptopa. Wszystkie ruchy są płynne, w około 60 klatkach na sekundę.

Ma też AI: czat, głos, słuchanie i sterowanie komputerem.

Potrzebuje Pythona 3.10 z tkinterem i bibliotek: `pip install pyttsx3 pyautogui sounddevice faster-whisper numpy pywin32`. Do AI: Ollama z modelem `mimo-v2.6:9b`, opcjonalnie VoiceStudio do głosu.

## Uruchomienie

Dwuklik na `clawd.pyw`. Autostart: skrót do pliku w `shell:startup`.

### Clawd.exe (najłatwiej)

Pobierz `Clawd.exe` z [Releases](https://github.com/maks2920x-jpg/duszek/releases), utwórz **własny, pusty folder** (np. `Clawd`), wsadź do niego exe i uruchom. Przy pierwszym starcie pobierze `clawd.pyw` z tego repozytorium, a potem go odpali (potrzebny Python 3.10 z tkinterem). Jeśli exe leży w Pulpicie, Pobranych albo w folderze z innymi plikami, poprosi o przeniesienie do osobnego folderu. Adres pobierania można zmienić plikiem `clawd.url` obok exe.

Aktualizacja: exe pobiera `clawd.pyw` tylko wtedy, gdy nie ma go w folderze. Żeby dostać nową wersję, usuń stary `clawd.pyw` i uruchom `Clawd.exe` jeszcze raz (folder `ustawienia` zostaw).

Exe budujesz sam przez `build.ps1` z `launcher.cs` (kompilator C# jest wbudowany w Windows).

Przy pierwszym uruchomieniu pojawia się okno ustawień: język (polski / angielski), ubranie i głośność efektów dźwiękowych. Zmienisz je potem w menu prawego przycisku → „Ubranie i ustawienia…”; zapisują się w folderze `ustawienia`.

## Ubrania

Prawy przycisk na Clawdzie → „Ubranie i ustawienia…”. Strzałkami `<` `>` wybierasz rzecz, a Clawd od razu się przebiera. Przycisk „Losuj strój” dobiera wszystko losowo.

<img src="img/garderoba.png" alt="Okno ustawień z garderobą, na nim stoi niebieski Clawd w koronie, okularach i szaliku" width="300">

![Wszystkie ubrania i kolory Clawda](img/ubrania.png)

| Miejsce | Do wyboru |
|---------|-----------|
| Głowa | czarodziej, korona, mikołaj, czapka, cylinder, słuchawki, kocie uszy |
| Oczy | okulary, ciemne okulary |
| Szyja | szalik, muszka, peleryna |
| Łapka | różdżka, kwiatek, kubek |
| Kolor | pomarańczowy, niebieski, zielony, różowy, fioletowy, złoty |

Każde miejsce oprócz koloru może też zostać puste. Dawna skórka Wizard sama zamienia się w kapelusz i różdżkę.

## Sterowanie

- przeciągnij i puść w ruchu: rzut
- Shift + puść: siedzi tam, gdzie upuścisz; Ctrl + puść: wisi
- puszczony nad oknem ląduje na nim i jeździ razem z oknem
- dwuklik: drzemka / pobudka; prawy przycisk: menu (Reset, jazda na kursorze, drzemka, schowaj, zamknij)
- Ctrl+Alt+H: schowaj / pokaż; Ctrl+Alt+C: zejdź z kursora
- Ctrl+Alt+T: czat; przytrzymaj Ctrl+Alt+V i mów; Esc przerywa jego akcje

## Laptop przy Claude Code

Clawd patrzy na plik `~/.claude/duszek_busy`. Dodaj do `~/.claude/settings.json` hooki, które go tworzą i usuwają:

```json
"hooks": {
  "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "touch ~/.claude/duszek_busy", "async": true}]}],
  "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "touch ~/.claude/duszek_busy", "async": true}]}],
  "Stop": [{"hooks": [{"type": "command", "command": "rm -f ~/.claude/duszek_busy", "async": true}]}],
  "StopFailure": [{"hooks": [{"type": "command", "command": "rm -f ~/.claude/duszek_busy", "async": true}]}]
}
```

Błędy zapisują się w `~/.claude/duszek.log`.

## Autorzy

- [maks2920x-jpg](https://github.com/maks2920x-jpg) – twórca
- [FoczkaDev](https://github.com/FoczkaDev) – pomaga przy projekcie
