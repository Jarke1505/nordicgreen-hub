# GitHub and LinkedIn Copy

Ready-to-paste publication text for the NordicGreen Hub portfolio case.

---

## GitHub About

**Short description**

```text
ESG/CSRD data platform for Finnish commercial property: Medallion architecture, GDPR tokenization, IoT quarantine, and an idempotent SQLite PoC.
```

**Topics**

```text
data-architecture
esg
csrd
medallion-architecture
kimball
gdpr
data-quality
data-lineage
finops
sqlite
python
dbt
azure
finland
```

---

## LinkedIn — English

NordicGreen Hub is a portfolio case for ESG / CSRD reporting in Finnish commercial property.

The business problem is familiar: 15 buildings, four dirty source families, and no shared building key. Hourly Helen / Fortum feeds contain gaps, negatives, and duplicates. ERP invoices are booked to legal entities. Building-manager spreadsheets mix waste figures with tenant contact data.

I designed and proved a governed batch platform:

- Medallion flow from Bronze evidence to Silver conform to a Gold Kimball star schema
- GDPR tokenization so name, email, and phone stay outside the reporting mart
- Quarantine for anomalous IoT rows instead of silent correction
- Idempotent reloads of the same `batch_id`
- DQ checks at 11/11 PASS, with invoice allocation variance at 0.0 against a 1% threshold
- FinOps constraint: batch processing and a cloud run-rate target below €400 / month

The local PoC runs on Python and SQLite. The contracts are written so the same grains can move to Azure, Snowflake, Fabric, or Databricks without changing the published model.

Repository artefacts include discovery, As-Is profiling, ADRs, the Gold DDL, and a review proof pack.

#DataArchitecture #ESG #CSRD #GDPR #MedallionArchitecture #DataQuality #FinOps

---

## LinkedIn — Russian

NordicGreen Hub — портфолио-кейс платформы ESG / CSRD для финской управляющей компании коммерческой недвижимостью.

Исходная картина типична для отрасли: 15 зданий, четыре «грязных» источника и нет общего ключа здания. Почасовые данные Helen / Fortum приходят с пропусками, отрицательными значениями и дублями. Счета ERP привязаны к юрлицам, а не к зданиям. Excel управляющих смешивает отходы с персональными данными арендаторов.

В кейсе спроектирована и проверена управляемая batch-платформа:

- Medallion: Bronze как доказательная база, Silver для очистки, Gold как Kimball star schema
- GDPR-токенизация: ФИО, email и телефон не попадают в отчётные витрины
- Карантин аномалий IoT вместо тихой правки
- Идемпотентный повторный прогон того же `batch_id`
- DQ 11/11 PASS, отклонение аллокации счетов 0.0 при пороге 1%
- FinOps: batch-обработка и ориентир облачных затрат ниже €400 в месяц

Локальный PoC работает на Python и SQLite. Контракты данных сохранены так, чтобы те же зерна можно было перенести в Azure, Snowflake, Fabric или Databricks без смены опубликованной модели.

В репозитории есть discovery, As-Is profiling, ADR, Gold DDL и пакет для ревью.

#DataArchitecture #ESG #CSRD #GDPR #MedallionArchitecture #DataQuality #FinOps
