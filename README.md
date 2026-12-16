# NQ Replay

Een lokale oefenapp voor de eerste twee uur van de New York-opening. React + Lightweight Charts, een Python-server en SQLite. Gebruikt de reeds gedownloade Databento-data; de app heeft geen API-key nodig en doet geen betaalde API-aanvragen.

## Starten op je Mac

Dubbelklik op `start.command`, of voer uit:

```sh
cd /Users/bertvanderlingen/nq-replay
npm ci
npm run build
python3 backend/server.py
```

Open **http://localhost:8765**. Stoppen: Ctrl+C in de terminal. Node.js 22+ en Python 3.11+ zijn nodig. Na de eerste installatie werkt de app zonder internet.

De databron staat standaard in `~/Downloads/databento/nq-2026`. Een andere locatie:

```sh
NQ_DATA_DIR=/pad/naar/nq-2026 python3 backend/server.py
```

## Spelen

1. Kies **Nieuwe blinde sessie**. Een willekeurige, bij voorkeur nog niet gespeelde dag wordt geladen. Je ziet premarket vanaf 08:30; de replay staat gepauzeerd om 09:30.
2. Stel stop- en doelafstand in punten in, kies Long of Short en druk op afspelen. Een order vult op de volgende transactie. Je handelt altijd één NQ-contract.
3. Kies 1× tot 120× snelheid. De browser pauzeert bij het verbergen van de tab. Bij herladen hervat je dezelfde sessie, gepauzeerd.
4. Versleep de SL- en TP-lijnen; de replay pauzeert tijdens slepen. Je kunt ook exacte prijzen invullen in het positieblok. De instapprijs blijft vaststaan.
5. Om 11:30 sluit de resterende positie en wordt de datum onthuld. **Sessie afronden** verwerkt de resterende transacties met je bestaande stop en target en gaat dan naar het resultaat.
6. Bekijk **Prestaties** voor totaalresultaat, winpercentage, sessiegeschiedenis en gemiddelde netto P&L per weekdag en instapblok van 15 minuten. Nulresultaten tellen als niet-winnende trades. Alleen afgeronde sessies tellen mee. De aantallen trades staan bij de gemiddelden.

De grafiek bevat 1- en 5-minutencandles met volume. Een lopende candle bestaat uitsluitend uit reeds verstreken transacties. De frontend ontvangt geen echte datum, toekomstige ticks of toekomstige candles tijdens een actieve sessie; de horizontale as gebruikt een fictieve datum met New York-kloktijden. Na afloop blijft de volledige grafiek beschikbaar.

## Data en simulatie

- 239 geschikte beursdagen uit de huidige download, 2 januari t/m 14 december 2026. Gesloten Amerikaanse cashmarktdagen worden uitgesloten op basis van de [NYSE-kalender](https://www.nyse.com/trade/hours-calendars). Een halve beursdag blijft bruikbaar als de ochtend open is.
- Bron: `GLBX.MDP3`, `trades`, `NQ.v.0`. Ruwe CSV-bestanden worden alleen gelezen. De prijs is geschaald met 1e9 en volume komt uit `size`; candles worden op `ts_event` opgebouwd. Voor gelijke tijdstempels blijft de bronvolgorde behouden.
- NQ: $20 per punt en een tick van 0,25 punt ($5), volgens de [CME-specificatie](https://www.cmegroup.com/markets/equities/nasdaq/e-mini-nasdaq-100.contractSpecs.html).
- Marktinstap en handmatig sluiten: eerstvolgende transactie plus ongunstige slippage. Stop: uitvoering op de koers die de stop raakt/passeert, plus slippage. Take-profit: uitvoering op het ingestelde doel bij aanraken/passage, zonder positieve slippage.
- Standaardcommissie $2,50 per zijde en slippage 1 tick zijn oefenaannames, geen brokerquote. Ze zijn instelbaar voor de volgende sessie. De aannames blijven gedurende een sessie vast.
- Om 11:30 gebruiken we de laatst beschikbare transactie vóór 11:30, plus ongunstige uitstapslippage. De bronselectie bevat geen transactie op of na 11:30.
- Deze transactiesimulatie modelleert geen bid/ask-spread, wachtrijpositie of beschikbare liquiditeit. Een aangeraakt target kan daardoor optimistischer vullen dan in de echte markt.
- Bij het terugkijken in TradingView kan een doorlopend contract een andere rollmethode of prijsaanpassing gebruiken. Gebruik de onthulde datum en controleer de contractperiode.

## Opslag en Docker

Resultaten en actieve sessies staan in `storage/replay.sqlite3`. Maak een kopie van deze map om je voortgang te bewaren. De brondata staat buiten het project. De oudere projecten `nq-open-trainer` en `nq-open-trainer-review` worden niet gewijzigd.

Met Docker Desktop gestart:

```sh
docker compose up --build -d
```

Open dezelfde URL, http://localhost:8765. Stop eerst de lokale Python-server als die poort al bezet is. Compose mount de data alleen-lezen en gebruikt dezelfde lokale `storage`-map. Stoppen: `docker compose down`. De database blijft behouden.

De Compose-configuratie is gecontroleerd. De containerbuild is op deze Mac nog niet uitgevoerd omdat de Docker-daemon niet draaide.

## Verificatie

```sh
npm test
npm run build
npx playwright test
```

De browsertests gebruiken een aparte tijdelijke SQLite-database en echte lokale marktdata; ze vervuilen je resultaten niet. Zo nodig eerst `npx playwright install chromium` uitvoeren. De tests controleren onder meer datumafscherming, volumeopbouw, marktorders, versleepbare niveaus, hervatten, automatisch sluiten, analyses, mobiele layout en servervalidatie. Afbeeldingen van de browsertests staan in `test-results/`.

De lokale server luistert standaard alleen op 127.0.0.1. Dit prototype is bedoeld voor één lokale gebruiker, zonder login. Een processtop pauzeert de sessie; na herstart en herladen worden de opgeslagen tijd en positie hersteld.

Charts: [TradingView Lightweight Charts](https://www.tradingview.com/lightweight-charts/), Apache-2.0. De verplichte attributie staat in de interface en licentiecommentaren blijven in de build behouden.
