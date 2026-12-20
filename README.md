# Duszek

Pomarańczowy pikselowy stworek na pulpit Windows. Chodzi po ekranie i po wszystkich monitorach, siada na górnych krawędziach okien i jeździ razem z nimi. Można go rzucać myszką. Kiedy pracuje Claude Code, siada bokiem i stuka w laptopa.

Są dwie wersje:

| Plik | Co ma | Czego potrzebuje |
|------|-------|------------------|
| `duszek_lite.pyw` | sam stworek: animacje, okna, monitory, laptop przy Claude Code | Python 3 z tkinterem (standardowa instalacja), nic więcej |
| `duszek.pyw` | to co Lite + AI: czat, głos, słuchanie, sterowanie komputerem | Python 3.10, Ollama z modelem `mimo-v2.6:9b`, `pip install pyttsx3 pyautogui sounddevice faster-whisper numpy pywin32`, opcjonalnie VoiceStudio do głosu |

## Uruchomienie

Dwuklik na wybrany plik `.pyw`. Autostart: skrót do pliku w `shell:startup`.

## Sterowanie

- przeciągnij i puść w ruchu: rzut
- Shift + puść: siedzi tam, gdzie upuścisz; Ctrl + puść: wisi
- puszczony nad oknem ląduje na nim i jeździ razem z oknem
- dwuklik: drzemka / pobudka; prawy przycisk: menu (Reset, jazda na kursorze, drzemka, schowaj, zamknij)
- Ctrl+Alt+H: schowaj / pokaż; Ctrl+Alt+C: zejdź z kursora

Tylko wersja z AI: Ctrl+Alt+T czat, przytrzymaj Ctrl+Alt+V i mów, Esc przerywa jego akcje.

## Laptop przy Claude Code

Duszek patrzy na plik `~/.claude/duszek_busy`. Dodaj do `~/.claude/settings.json` hooki, które go tworzą i usuwają:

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
