# Konzept: Timer (Issue #115)

Status: Umgesetzt. Alle Punkte sind entschieden.

## Ziel

Chat-User starten über Commands Timer. Nach Ablauf entfernt sich der Timer selbst und schickt eine Nachricht in den Chat, in dem er gestartet wurde.

## Scope (entschieden)

Timer sind pro Plattform getrennt. Der Scope ist:

- Twitch: `(bot_id, Twitch-Channel)`
- Discord: `(bot_id, Discord-Kanal)`

Konsequenzen:

- `!timer stop` ohne Angabe betrifft nur Timer im eigenen Scope.
- IDs und Namen müssen nur innerhalb ihres Scopes eindeutig sein.
- Die Ablauf-Nachricht geht in den Twitch-Channel bzw. Discord-Kanal, in dem der Timer gestartet wurde.

## Commands

Mindest-Permission-Level: `show` für User (wie `!quote`). `start`, `stop`, `add` und `sub` für Special User (VIP) und höher (wie `!com`). `timer` kommt in `RESERVED_NAMES`.

| Command                                      | Wirkung                                                                                |
|----------------------------------------------|----------------------------------------------------------------------------------------|
| `!timer start [name] <dauer> [@mention ...]` | Startet einen Timer. Mentions dürfen an beliebiger Stelle stehen. Antwort mit ID (und Name). |
| `!timer stop [id\|name]`                     | Stoppt einen Timer. Ohne Angabe nur, wenn im Scope genau ein Timer läuft.              |
| `!timer show`                                | Listet alle Timer im Scope mit ID, Name und Restzeit.                                  |
| `!timer show <id\|name>`                     | Zeigt die Details eines Timers: ID, Name, vergangene Zeit und Restzeit.                |
| `!timer add [id\|name] <dauer>`              | Verlängert einen Timer. Ohne Angabe nur, wenn im Scope genau ein Timer läuft.          |
| `!timer sub [id\|name] <dauer>`              | Verkürzt einen Timer. Ohne Angabe nur, wenn im Scope genau ein Timer läuft. Ist die Dauer gleich der Restzeit oder größer, kommt ein Fehler mit Hinweis auf `stop`. |
| `!timer` und `!timer <unbekannter Unterbefehl>`, sowie `start\|stop\|add\|sub` mit fehlenden oder ungültigen Argumenten | Hilfetext zur Syntax. |

**Einheitliche Reihenfolge (entschieden):** Alle Unterbefehle folgen `!timer <aktion> [id|name] <dauer>`, soweit der Befehl diese Teile hat. Die optionale Referenz steht also immer vor der Dauer. Ob ein Token Referenz oder Dauer ist, entscheidet die Anzahl der Argumente, nicht ihr Inhalt: Bei `add`/`sub` mit zwei Argumenten ist das erste die Referenz und das zweite die Dauer, mit einem Argument ist es die Dauer. Das ist nötig, weil eine reine Zahl sowohl ID als auch Dauer (Minuten) sein kann: `!timer add 2 5` verlängert Timer `#2` um 5 Minuten, `!timer add 5` verlängert den einzigen Timer um 5 Minuten.

`!timer show <id|name>` mit einer Referenz, die keinen Timer im Scope trifft, antwortet mit `NO_DATA` („unknown identifier“).

### Anzeige

Zeiten und Dauern werden immer lesbar formatiert. Rohwerte wie `12545.25` oder `55415` kommen nie im Chat vor.

**Liste (`!timer show`):** pro Timer ID, Name (falls vorhanden) und Restzeit, z. B. `#1 pizza: 4m 5s | #2: 1h 29m 10s`.

**Detailansicht (`!timer show <id|name>`):** ID, Name, vergangene Zeit und Restzeit, z. B.:

`#1 pizza | Vergangen: 4m 5s | Verbleibend: 25m 55s`

- **Nur relative Dauern:** Es gibt keine Start- und Endzeit als Uhrzeit. Damit entfallen Zeitzonen und Datumsformate, und `started_at` bleibt ein interner Wert der monotonen Uhr.
- **Dauern** (vergangen, verbleibend): kompakt und ohne Nullen, z. B. `1h 29m 10s`, `4m 5s`, `45s`.

Sind keine Timer aktiv, kommt eine entsprechende Meldung (`NO_TIMERS`). Da die Zahl der Timer nur über die Umgebungsvariable begrenzt ist (siehe „Limit“), kann die Liste lang werden. Sie wird deshalb auf die Zeichengrenze der Plattform gekürzt, mit einem Hinweis, wie viele Timer nicht angezeigt werden (z. B. `... und 12 weitere`).

### Namen und IDs

- Der Name ist ein einzelnes Token ohne Whitespace.
- Namen werden immer in Kleinbuchstaben umgewandelt (`.lower()`), gespeichert, verglichen und angezeigt. `Pizza` und `pizza` sind derselbe Name. Ob dafür ein vorhandener Helper wie `identifier_for_db` passt, wird bei der Umsetzung geprüft.
- Der Name darf nicht als `int` parsbar sein (wie `_to_int` in `handle_commands.py`). Ziffern im Namen sind sonst erlaubt, z. B. `pizza2`.
- Der Name darf nicht als Dauer parsbar sein (`parse_duration` gelingt). Ohne diese Regel würde bei `!timer start 1h 30m` das `1h` still zum Namen. Namen wie `5m` oder `10s` sind damit nicht möglich.
- Der Name darf keine Mention sein. Das gilt für Mentions aus `message.mentions` und zusätzlich für jedes Token mit führendem `@` oder `<`. Das deckt auch Fälle ab, die der Payload nicht als User-Mention liefert: Rollen- und Kanal-Mentions auf Discord (`<@&id>`, `<#id>`), `@everyone`, und `@name` als reiner Text auf Discord.
- Die ID zählt pro Scope hoch.
- Auflösung von `id|name`: Ist die Referenz als `int` parsbar, ist es eine ID, sonst ein Name. Das ist eindeutig, weil dieselbe Prüfung Namen verbietet, die als `int` parsbar sind. Es muss dieselbe Funktion für beide Stellen genutzt werden.

### Dauer (entschieden)

Eine Hilfsfunktion `parse_duration(text) -> Result[int]` (Ergebnis in ganzen Sekunden) wird für `start`, `add` und `sub` genutzt.

Format:

- Eine reine Zahl bedeutet Minuten: `10` = 10 Minuten.
- Alternativ besteht die Dauer aus Teilen `<zahl><einheit>` ohne Leerzeichen, mit den Einheiten `h`, `m`, `s`.
- Die Teile stehen in der Reihenfolge `h`, `m`, `s`, jede Einheit höchstens einmal.
- Groß- und Kleinschreibung ist egal.
- Grenzen: mindestens 1 Sekunde. Es gibt kein Maximum. Zahlen, die so groß sind, dass die Endzeit nicht mehr als `float` darstellbar ist (`OverflowError`), werden als `INVALID_DURATION` abgelehnt.

| Eingabe   | Ergebnis             |
|-----------|----------------------|
| `10`      | 10 Minuten           |
| `90s`     | 1 Minute 30 Sekunden |
| `5m`      | 5 Minuten            |
| `1h30m`   | 1 Stunde 30 Minuten  |
| `2h15m30s`| 2 h 15 m 30 s        |
| `1h1h`    | Fehler (Einheit doppelt) |
| `30m1h`   | Fehler (Reihenfolge) |
| `0`, `0s` | Fehler (unter dem Minimum) |
| `25h`     | 25 Stunden (kein Maximum) |
| `1.5h`    | Fehler (keine Kommazahlen) |
| `abc`     | Fehler (ungültiges Format) |
| (leer)    | Fehler (ungültiges Format) |

Regex als Grundlage: `^(?:([0-9]+)h)?(?:([0-9]+)m)?(?:([0-9]+)s)?$` für die Einheiten-Form, `^[0-9]+$` für die reine Zahl. Beide mit ASCII-Ziffern (nicht `\d`, das in Python auch andere Ziffern erkennt). Der leere String passt auf die Einheiten-Regex und wird deshalb ausdrücklich als `INVALID_DURATION` abgelehnt.

Hinweis: Leerzeichen trennen Tokens. `1h 30m` ist keine Dauer, sondern die Dauer `1h` und ein weiteres Token (siehe „Namen und IDs“).

Neue `ResultState`s dafür: `INVALID_DURATION`, `DURATION_TOO_SHORT`.

## Parsing der optionalen Parameter

Das `match` in `handle_build_in_command` entscheidet nur den Unterbefehl und fängt den Rest per `*rest` ein, wie bei `!com add`. Die Rechte ergeben sich aus dem Abschnitt, in dem der Case steht (siehe „Rechte“):

```python
# permission level special user (VIP)
case ["!timer", "start", _, *_]:
    arguments = tokens[2:]
    result = start_timer_core(message, arguments)
    ...
case ["!timer", "stop", *_]:
    ...
case ["!timer", "add", _, *_]:
    # zwei Argumente: id|name und Dauer, ein Argument: nur Dauer
    reference = tokens[2] if len(tokens) > 3 else None
    duration = tokens[3] if len(tokens) > 3 else tokens[2]
    ...
case ["!timer", "sub", _, *_]:
    ...  # wie add
case ["!timer", "start" | "stop" | "add" | "sub", *_]:
    # fehlende/ungültige Argumente
    return message.to_response_message("Invalid command format. Use '!timer start|stop|add|sub ...'")

# permission level user
case ["!timer", "show"]:
    # Liste aller Timer im Scope
    ...
case ["!timer", "show", reference, *_]:
    # Detailansicht: reference ist eine ID oder ein Name
    ...
case ["!timer", "start" | "stop" | "add" | "sub", *_]:
    # User ohne VIP-Recht erreichen den Abschnitt oben nicht
    return message.to_response_message("You are not allowed to use this command.")
case ["!timer", *_]:
    # `!timer`, unbekannter Unterbefehl
    return message.to_response_message("Invalid command format. Use '!timer start|show|stop|add|sub ...'")
```

Weil Liste und Detailansicht hinter `show` stehen, gibt es keinen Case, der ein beliebiges Token als Timer-Referenz auffasst. `!timer start`, `!timer stop` oder `!timer foo` können deshalb nie als Timer-Name missverstanden werden. Der „not allowed“-Fall steht vor dem allgemeinen Hilfetext, damit Nutzer ohne Recht diese Meldung bekommen.

Die Auswertung der optionalen Token liegt in einer reinen Hilfsfunktion in `core/timer.py`:

1. `message.mentions` ist die Quelle für die Mentions des Timers. Auf Discord kommt sie aus dem Payload der Original-Nachricht, auf Twitch aus den `@`-Wörtern des Textes. Die Schreibweise ist `UserRef.render_mention()`, auf Discord also nur `<@id>`.
2. Die Liste wird dedupliziert (die `UserRef`s sind `frozen` und damit vergleichbar), und erst danach gegen das Limit `MAX_MENTIONS_PER_TIMER` geprüft (siehe unten). `@anna @anna` zählt also einmal.
3. Auf Discord enthält `message.mentions` auch den Autor einer beantworteten Nachricht, wenn der Reply ihn pingt. Das ist gewollt: Antwortet jemand auf eine Nachricht und startet einen Timer, gilt der Timer auch für den Beantworteten. Der Bot selbst wird nicht als Mention übernommen (Antwort auf eine Bot-Nachricht). Wie Twitch Replies im Text darstellt, wird bei der Umsetzung geprüft.
4. Tokens nach `start`, die der `render_mention()`-Ausgabe einer Mention aus `message.mentions` entsprechen, gelten als Mention und werden aus den Positionsargumenten entfernt. Mentions dürfen an beliebiger Stelle stehen.
5. Die übrigen Tokens sind Positionsargumente `[name] <dauer>`: Ein Token ist die Dauer, zwei Tokens sind Name und Dauer. Kein Token ergibt `INVALID_DURATION`, mehr als zwei ergeben `TOO_MANY_ARGUMENTS`.
6. Der Name wird validiert (leer, als `int` parsbar, als Dauer parsbar, führendes `@` oder `<`) und in Kleinbuchstaben umgewandelt. Die alte Reihenfolge `!timer start 10m pizza` scheitert deshalb mit `INVALID_TIMER_NAME`.
7. Rückgabe: `(name: str | None, seconds: int, mentions: list[UserRef])`. Ohne Mention ist die Liste leer.

Die Position der Mentions ist damit egal (`pizza 5m @anna @bob`, `@anna pizza @bob 5m`, `@anna @bob pizza 5m`). Die Funktion ist rein und ohne Chat und Datenbank testbar. Dieselbe Funktion löst `id|name` bei `stop`, `add`, `sub` und der Detailansicht auf.

## Ablauf-Nachricht

- Der Starter (`message.sender`) wird immer getaggt, und zwar als Erster (entschieden, ersetzt den früheren Fallback).
- Zusätzlich werden alle Mentions vom Start getaggt (auch durch einen Discord-Reply). Hat sich der Starter selbst erwähnt, wird er nur einmal getaggt.
- Das Tag ist jeweils `render_mention()`, mehrere Tags werden mit Leerzeichen getrennt.
- Beispiel: `<@123> <@456> Timer 'pizza' (1h 30m) ist abgelaufen.` Die Klammer zeigt `total_seconds`, formatiert wie die Restzeit.
- Twitch: Versand über `TwitchChat.send_broadcast_message`.
- Discord: Die `send`-Funktion des Timers sendet über `original_message.channel` direkt in den Start-Kanal. Eine Erweiterung der `Chat`-Klassen ist dafür nicht nötig.

## Mechanik

Jeder Timer ist ein veränderbares `Timer`-Objekt im Speicher. Der Task, der auf das Ende wartet, ist ein Feld des Objekts. Ein `TimerStorage` hält alle Timer, sodass der Command-Handler sie über Scope und ID bzw. Name wiederfindet, um sie zu verändern oder zu stoppen. Die Mechanik folgt bewusst nicht dem Polling der Broadcast Messages, weil 30 s für Timer zu grob sind. Das Storage liegt in `core/types/`, erreichbar über `PROGRAMM_PARTS`, die Logik in `core/timer.py`.

### Datenmodell

```python
@dataclass(frozen=True)
class TwitchTimerScope:
    bot_id: int
    channel_name: str


@dataclass(frozen=True)
class DiscordTimerScope:
    bot_id: int
    server_id: int
    channel_id: int


type TimerScope = TwitchTimerScope | DiscordTimerScope


@dataclass
class Timer:
    id: int
    name: str | None
    scope: TimerScope
    starter: UserRef
    mentions: list[UserRef]               # leer, wenn keine angegeben
    send: Callable[[str], Awaitable[None]]
    started_at: float                     # time.monotonic() beim Start, ändert sich nie
    total_seconds: int                    # Gesamtdauer, anfangs die Eingabe des Nutzers
    task: asyncio.Task[None] | None = field(default=None, repr=False)

    @property
    def ends_at(self) -> float:
        return self.started_at + self.total_seconds

    @property
    def elapsed_seconds(self) -> int:
        return math.floor(time.monotonic() - self.started_at)

    @property
    def remaining_seconds(self) -> int:
        # aufgerundet, damit die Anzeige nie "0s" zeigt, solange der Timer noch läuft
        return max(0, math.ceil(self.ends_at - time.monotonic()))
```

- **Scope:** Er ist ein unveränderbarer, hashbarer Schlüssel und dient als Dict-Key.
- **`send`:** Die Funktion wird beim Start gebaut. Twitch: `chat.send_broadcast_message`. Discord: `original_message.channel.send`. Der Timer kennt so keine Plattform-Typen, und Tests setzen eine Fake-Funktion ein.
- **Zeit:** Gespeichert werden genau zwei Zeitwerte: `started_at` (Startzeitpunkt in Sekunden auf der monotonen Uhr, nicht die Wanduhr) und `total_seconds` (Gesamtdauer in ganzen Sekunden). Alles andere wird daraus berechnet und nicht separat gespeichert, damit es keinen Wert gibt, der auseinanderlaufen kann:
  - `ends_at = started_at + total_seconds`
  - `elapsed_seconds`: vergangene Zeit seit dem Start
  - `remaining_seconds`: Restzeit bis zum Ende
  
  Alle drei sind Properties der Klasse `Timer`. Systemuhr-Sprünge stören den Timer nicht. Alle Schnittstellen (`parse_duration`, `start`, `shift`) rechnen in ganzen Sekunden. Nur die Anzeige formatiert sie als `1h 29m 10s`.
- **Gesamtdauer:** `total_seconds` ist die Overall-Duration des Timers. Beim Start ist es genau die Dauer, die der Nutzer eingegeben hat (in Sekunden). `add` erhöht sie, `sub` verringert sie. Verlängern und Verkürzen bewegen also nur diese eine Zahl, `started_at` bleibt der echte Start. Verwendet wird sie in der Ablauf-Nachricht (siehe dort).
- **Task-Referenz:** `asyncio` hält Tasks nur schwach. Der Task liegt deshalb im `Timer`-Objekt im Storage.

### Storage

```python
class TimerStorage:
    def __init__(self, max_timers_per_bot: int) -> None:
        self._max_per_bot: int = max_timers_per_bot
        self._timers: dict[TimerScope, dict[int, Timer]] = {}
        self._next_id: dict[TimerScope, int] = {}

    def in_scope(self, scope: TimerScope) -> list[Timer]: ...
    def find(self, scope: TimerScope, reference: str) -> Timer | None: ...   # int-parsbar -> ID, sonst Name
    def start(self, ..., duration_seconds: int) -> Timer: ...      # Limit/Name prüfen, ID vergeben, Task starten
    def shift(self, timer: Timer, seconds: int) -> None: ...   # verlängern (> 0) oder verkürzen (< 0)
    def stop(self, timer: Timer) -> None: ...                # aus dem Dict entfernen, task.cancel()
    def stop_all_for_scope(self, scope: TimerScope) -> None: ...
    def stop_all_for_discord_server(self, bot_id: int, server_id: int) -> None: ...
    def stop_all_for_bot(self, bot_id: int) -> None: ...
    def cleanup(self) -> None: ...
```

- **IDs:** Pro Scope zählt ein Zähler hoch. Solange im Scope Timer laufen, wird keine ID wiederverwendet. Wird der letzte Timer des Scopes entfernt (gestoppt oder abgelaufen), beginnt der Zähler wieder bei 1 (entschieden).
- **`find`:** Ist die Referenz als `int` parsbar, ist es eine ID, sonst ein Name. Dafür wird dieselbe Funktion genutzt, die Namen verbietet, die als `int` parsbar sind.
- **`shift`:** Es ändert nur `timer.total_seconds += seconds`. `ends_at` und die Restzeit folgen daraus. Dann bricht es den alten Task ab und startet einen neuen Task für dasselbe `Timer`-Objekt (`timer.task` wird ersetzt). Verlängern und Verkürzen laufen so über denselben Pfad. Beim Verkürzen wird vorher geprüft, dass `total_seconds + seconds > elapsed_seconds` gilt, also die Restzeit größer als 0 bleibt. Sonst kommt der Fehler `REDUCTION_TOO_LARGE` mit Hinweis auf `!timer stop`.
- **Rückgabewerte:** Im echten Code geben `start`, `shift` und `stop` `Result`-Objekte zurück (`TIMER_LIMIT_REACHED`, `ALREADY_EXISTS`, `NO_DATA`, `REDUCTION_TOO_LARGE`). Die Prüfung von `state` und `value` folgt der Projektregel.

### Task

```python
async def _run(self, timer: Timer) -> None:
    while (remaining := timer.ends_at - time.monotonic()) > 0:
        await asyncio.sleep(remaining)
    self._remove(timer)                           # zuerst entfernen ...
    try:
        await timer.send(_expired_text(timer))    # ... dann senden
    except Exception as e:
        log_default(LogLevel.ERROR, f"timer {timer.id}: failed to send expiry message: {e}")
```

### Operationen

| Aktion | Ablauf |
|---|---|
| `!timer start pizza 10m` | `parse_duration` und `parse_start_args`, dann `storage.start(...)`: Limit und Name prüfen, `Timer` anlegen, Task per `asyncio.create_task` starten. Antwort mit der ID. |
| `!timer add pizza 5` | `storage.find(scope, "pizza")`, dann `storage.shift(timer, 300)`. Der alte Task wird abgebrochen, ein neuer wartet auf die neue Endzeit. |
| `!timer sub pizza 2m` | Wie `add`, aber `storage.shift(timer, -120)`. Ist die Restzeit danach nicht größer als 0, kommt `REDUCTION_TOO_LARGE`. |
| `!timer stop 3` | `storage.find(scope, "3")`, dann `storage.stop(timer)`: aus dem Dict entfernen und `task.cancel()`. |
| `!timer show` | `storage.in_scope(scope)` und `timer.remaining_seconds` pro Eintrag. |
| `!timer show pizza` | `storage.find(scope, "pizza")`, dann Detailansicht aus `elapsed_seconds` und `remaining_seconds` (siehe „Anzeige“). |
| Ablauf | Der Task entfernt den Timer aus dem Dict und sendet danach. Ein später eintreffendes `stop` oder `add` findet ihn nicht mehr. |

Nach `add` und `sub` antwortet der Bot mit der neuen Restzeit, z. B. `Timer #1 pizza: 12m 30s verbleibend.` Das ist `remaining_seconds` nach dem `shift`, formatiert wie in der Liste.

Fehlt bei `stop`, `add` oder `sub` die Referenz `id|name`, gilt:

- Läuft im Scope genau ein Timer, wird dieser genommen.
- Läuft kein Timer, kommt `NO_TIMERS`.
- Laufen mehrere Timer, kommt `AMBIGUOUS_TIMER` mit dem Text „multiple timers, specify an id or name“.

### Eigenschaften

- **Zugriff:** Der Command-Handler erreicht über `find` dasselbe `Timer`-Objekt, das der Task hält.
- **Verlängern und Verkürzen:** Ein schlafender Task bemerkt eine nach vorn verschobene Endzeit nicht. Deshalb ersetzt `shift` bei jeder Änderung den Task. Das ist sicher: Ein Timer, der im Dict liegt, schläft immer in `asyncio.sleep`. Zwischen dem Ende der Warteschleife und dem Entfernen aus dem Dict gibt es kein `await`. Der abgebrochene Task kann also nie mitten im Senden stecken.
- **Race-Freiheit:** Storage-Operationen sind synchron und laufen in einer Event-Loop, es sind keine Locks nötig. Limit prüfen und Einfügen passieren in `start` in einem Schritt.
- **Stop während des Sendens:** Der Timer ist dann schon aus dem Dict entfernt. `find` liefert ihn nicht mehr.
- **Kosten:** Ein schlafender Task ist billig. Auch 1000 Timer sind unkritisch.

### Weitere Umsetzungspunkte

- Fehler laufen über `Result` mit neuen `ResultState`s und Einträgen in `_result_lookup`. Dabei werden wie im Projekt üblich `Result.state` und `Result.value` beide geprüft.

### Persistenz (entschieden)

Timer überleben einen Neustart (ersetzt die frühere Entscheidung „nur im Speicher“). Die Mechanik im Speicher bleibt unverändert, jede Änderung wird zusätzlich in die Datenbank geschrieben (`core/timer_persistence.py`).

- **Tabellen:** `timers` (Scope, Nummer, Name, Starter, `started_at`, `total_seconds`) und `timer_mentions` (eine Zeile pro Mention). Wird ein Bot gelöscht, löscht die Datenbank seine Timer mit, und mit einem Timer dessen Mentions (`ON DELETE CASCADE`).
- **Schreiben:** `start` legt die Zeilen an, `add`/`sub` ändern `total_seconds`, Stoppen und Ablaufen löschen. Schlägt das Schreiben fehl, wird der Fehler geloggt, und der Timer läuft trotzdem weiter.
- **Uhr:** Die monotone Uhr gilt nur innerhalb eines Prozesses. Gespeichert wird deshalb die Wanduhr (Unix-Zeit) und beim Wiederherstellen umgerechnet. Die Zeit, in der der Bot aus war, zählt mit.
- **Shutdown:** `cleanup()` bricht nur die Tasks ab, die Zeilen bleiben stehen.
- **Startup:** `restore_timers()` läuft, nachdem die Chats angelegt sind und bevor Nachrichten verarbeitet werden. Die Chats sind dann noch nicht verbunden, deshalb wartet der Task jedes wiederhergestellten Timers zuerst auf die Verbindung. Ist der Timer schon abgelaufen, sendet er sofort danach und löscht die Zeile.
- **Nicht wiederherstellbar:** Ist der Chat nicht mehr verbunden (Channel, Server oder Bot entfernt bzw. deaktiviert), wird der Timer gelöscht. Läuft die ganze Plattform nicht (z. B. Login fehlgeschlagen), bleibt er für den nächsten Start gespeichert.
- **IDs:** Der Zähler setzt nach einem Neustart hinter der höchsten laufenden ID fort.

### Feature Flag (entschieden)

`can_timer` analog zu `can_quote`, damit das Feature im Web-Interface abschaltbar ist (README: „nearly all features can be turned off“). Das erfordert eine Alembic-Migration, Anpassungen am `FeatureFlagsDB`-Typ, an der Datenbankschicht und am Frontend.

Das Flag gilt pro Twitch-Channel bzw. Discord-Server. Ist es aus, können nur keine neuen Timer gestartet werden: `!timer start` antwortet mit `INACTIVE_FEATURE`.

**Laufende Timer laufen beim Ausschalten weiter** und senden ihre Ablauf-Nachricht (entschieden, ersetzt das frühere Stoppen beim Ausschalten). `show`, `stop`, `add` und `sub` funktionieren für sie weiterhin. Ein Hinweis am Schalter in der UI ist deshalb nicht nötig.

Gestoppt werden laufende Timer nur, wenn der Twitch-Channel, der Discord-Server oder der Bot entfernt bzw. deaktiviert wird (siehe „Randfälle und Schutz“).

### Rechte (entschieden)

Die Rechte regelt das `match` über Permission Levels, wie bei den anderen Commands:

- `show` (Liste und Detailansicht): User.
- `start`, `stop`, `add` und `sub`: Special User (VIP) und höher.

Es gibt keinen Vergleich mit dem Starter. Wer VIP-Rechte hat, darf Timer starten und jeden Timer im Scope stoppen, verlängern und verkürzen. Nutzer ohne Recht bekommen „You are not allowed to use this command.“ (siehe `match`-Skizze). Ein `PERMISSION_DENIED`-State ist dafür nicht nötig. Der `starter` im `Timer` dient nur noch als Tag in der Ablauf-Nachricht.

## Limit

Die maximale Zahl gleichzeitig laufender Timer pro Bot wird über eine Umgebungsvariable gesetzt, analog zu den Cooldowns in [app_context.py](../src/bot/core/app_context.py):

- Name: `MAX_TIMERS_PER_BOT` (entschieden).
- Parsing: `get_env_var_as_int_or_default`, neuer Eintrag `max_timers_per_bot` im `AppContext`.
- Default: 100 (entschieden). Der Wert darf bewusst sehr hoch gesetzt werden.
- `.env.sample` bekommt einen leeren Eintrag, die README beschreibt die Variable.
- Beim Start prüft der Timer das Limit über alle Scopes des Bots. Ist es erreicht, antwortet der Command mit einem neuen `ResultState` (`TIMER_LIMIT_REACHED`).
- Ungültige Werte (kleiner als 1) werden beim Laden auf den Default zurückgesetzt, und es wird eine Warnung geloggt (entschieden). Das gilt für beide Variablen. Ob dafür ein vorhandener Env-Helper erweitert oder eine kleine neue Hilfsfunktion nötig ist, wird bei der Umsetzung geprüft.

### Limit für Mentions (entschieden)

Auch die Zahl der Mentions pro Timer wird über eine Umgebungsvariable begrenzt:

- Name: `MAX_MENTIONS_PER_TIMER` (entschieden).
- Default: 20. Ungültige Werte (kleiner als 1) fallen mit Warnung auf den Default zurück.
- Wird das Limit beim Start überschritten, wird der Timer nicht angelegt. Der Bot antwortet mit einer Fehlermeldung im Chat (neuer `ResultState`, z. B. `TOO_MANY_MENTIONS`, mit Eintrag in `_result_lookup`).
- Parsing, `AppContext`, `.env.sample` und README wie beim Timer-Limit.

## Randfälle und Schutz

- Limit gleichzeitig laufender Timer pro Bot (`bot_id`, über alle Channels und Kanäle hinweg), siehe „Limit“. Die Dauer ist nicht begrenzt.
- Shutdown: alle Timer-Tasks werden gecancelt (analog `BroadcastMessageStorage.cleanup()`).
- Bot deaktiviert oder gelöscht (`update_bot_enabled_by_id`, `delete_bot`): Timer des Bots werden entfernt.
- Twitch-Chat verlassen (`TwitchChat.terminate`): Timer des Channels werden entfernt.
- Discord-Server entfernt (`DiscordClient.remove_server`): Timer aller Kanäle des Servers werden über `stop_all_for_discord_server(bot_id, server_id)` entfernt. Deshalb trägt `DiscordTimerScope` zusätzlich die `server_id`.
- Namenskollision im Scope: `ALREADY_EXISTS`.
- Ein Fehler beim Senden der Ablauf-Nachricht wird geloggt und darf den Timer-Task nicht unbehandelt abbrechen.

## Tests

- Parser für Dauer (inklusive leerem String und Nicht-ASCII-Ziffern), Name und Mention-Klassifizierung (beliebige Positionen, keine/eine/mehrere Mentions, doppelte Mentions, mehr als ein Name, ungültige Namen, Name als Dauer wie `30m`, Groß-/Kleinschreibung).
- Mentions bei einem Discord-Reply (Beantworteter wird getaggt, Bot selbst nicht).
- Storage-Logik (start, stop, add, sub, Eindeutigkeit, Limit, Auflösung `id|name`, `stop_all_for_scope`, `stop_all_for_discord_server`, `stop_all_for_bot`) mit gemocktem Sleep.
- `sub` mit Dauer gleich oder größer als die Restzeit (`REDUCTION_TOO_LARGE`).
- Rechte: Nutzer ohne VIP-Recht bekommen bei `start`, `stop`, `add` und `sub` „not allowed“ (auch bei `!timer start` bzw. `!timer stop` ohne Argumente), VIP und höher dürfen. `show` funktioniert für alle.
- Referenz fehlt bei `stop`, `add` und `sub`: kein Timer (`NO_TIMERS`), ein Timer, mehrere Timer (`AMBIGUOUS_TIMER`).
- Feature Flag aus: nur `start` antwortet mit `INACTIVE_FEATURE`. Laufende Timer laufen weiter, und `show`, `stop`, `add` und `sub` funktionieren.
- Entfernen eines Twitch-Channels bzw. Discord-Servers stoppt dessen Timer.
- Routing im `match`: `!timer` und `!timer unbekannt` geben den Hilfetext, `!timer start` ohne Argumente gibt für VIP den Hilfetext und für User „not allowed“, `!timer show unbekannt` gibt `NO_DATA`.
- Formatierung von Dauern (Sekunden zu `1h 29m 10s`, einschließlich `45s` und exakt einer Stunde).
- Env-Werte kleiner als 1 fallen mit Warnung auf den Default zurück.
- Ablauf-Nachricht mit einem Fake-`Chat` (Twitch und Discord).
- Reserved-Names-Sync-Test (`test_reserved_names_sync`) um `timer` ergänzt.

## Dokumentation

- README: neuer Abschnitt „Timer“ und neue Zeilen in der Tabelle „Build in Commands“.
- Hinweis, dass Timer nach einem Neustart weiterlaufen.

## Noch offen

Nichts.
