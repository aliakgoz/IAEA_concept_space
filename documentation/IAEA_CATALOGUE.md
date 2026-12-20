# IAEA publication catalogue

This page preserves the original 18-edition pilot. Use the [IAEA hierarchy](IAEA_HIERARCHY.md) for current coverage, publication selection and order.

The pilot contains 18 English-language editions. Each linked code opens the publisher's PDF. NROKS holds the bibliographic facts only. As of 2026-12-17 there are **18 citations, zero imported full texts and zero extracted claims from these publications**.

The first 12 entries cover the initial safety and waste management selection. The other six complete the references in the [concept map](https://nroks.aliakgoz.chatgpt.site/). No endorsement or official interpretation is implied.

| Publication | Title | Year | ISBN |
|---|---|---:|---|
| [SF-1](https://www-pub.iaea.org/MTCD/publications/PDF/Pub1273_web.pdf) | Fundamental Safety Principles | 2006 | 9201107064 |
| [GSR Part 1 (Rev. 1)](https://nucleus.iaea.org/sites/committees/Policy%20Documents/Complete%20Collections%20of%20Safety%20Standards/Complete%20collection%20English/GSR%20Part%201%20%28Rev.%201%29%20Governmental%2C%20Legal%20and%20Regulatory%20Framework%20for%20Safety.pdf) | Governmental, Legal and Regulatory Framework for Safety | 2016 | 9789201088154 |
| [GSR Part 2](https://gnssn.iaea.org/CSN/Relevant%20Documents/Safety%20Requirements/English/GSR%20Part%202.pdf) | Leadership and Management for Safety | 2016 | 9789201045164 |
| [GSR Part 3](https://gnssn.iaea.org/CSN/CSN%20training/Shared%20Documents/GSR%20Part%203.pdf) | Radiation Protection and Safety of Radiation Sources: International Basic Safety Standards | 2014 | 9789201353108 |
| [GSR Part 4 (Rev. 1)](https://www-pub.iaea.org/MTCD/Publications/PDF/Pub1714web-7976998.pdf) | Safety Assessment for Facilities and Activities | 2016 | 9789201091154 |
| [GSR Part 5](https://nucleus.iaea.org/sites/committees/Policy%20Documents/Complete%20Collections%20of%20Safety%20Standards/Complete%20collection%20English/GSR%20Part%205%20Predisposal%20Management%20of%20Radioactive%20Waste.pdf) | Predisposal Management of Radioactive Waste | 2009 | 9789201115089 |
| [GSR Part 6](https://nucleus.iaea.org/sites/committees/Policy%20Documents/Complete%20Collections%20of%20Safety%20Standards/Complete%20collection%20English/GSR%20Part%206%20Decommissioning%20of%20Facilities.pdf) | Decommissioning of Facilities | 2014 | 9789201026149 |
| [GSR Part 7](https://www-pub.iaea.org/MTCD/Publications/PDF/P_1708_web.pdf) | Preparedness and Response for a Nuclear or Radiological Emergency | 2015 | 9789201057150 |
| [SSR-5](https://gnssn.iaea.org/RTWS/hidra/Shared%20Documents/related%20IAEA%20SS/SSR-5.pdf) | Disposal of Radioactive Waste | 2011 | 9789201030108 |
| [GSG-3](https://nucleus.iaea.org/sites/committees/Policy%20Documents/Complete%20Collections%20of%20Safety%20Standards/Complete%20collection%20English/GSG-3%20The%20Safety%20Case%20and%20Safety%20Assessment%20for%20the%20Predisposal%20Management%20of%20Radioactive%20Waste.pdf) | The Safety Case and Safety Assessment for the Predisposal Management of Radioactive Waste | 2013 | 9789201348104 |
| [SSG-23](https://gnssn.iaea.org/RTWS/hidra/Shared%20Documents/related%20IAEA%20SS/SSG-23.pdf) | The Safety Case and Safety Assessment for the Disposal of Radioactive Waste | 2012 | 9789201283108 |
| [IAEA-TECDOC-1814](https://www-pub.iaea.org/MTCD/Publications/PDF/TE-1814_web.pdf) | Contents and Sample Arguments of a Safety Case for Near Surface Disposal of Radioactive Waste | 2017 | 9789201045171 |
| [SSR-2/1 (Rev. 1)](https://nucleus.iaea.org/sites/committees/Set%20of%20valid%20safety%20standards%20202409/safety%20standards_%20valid%20set/SSR-2.1%20%28Rev.%201%29%20Safety%20of%20Nuclear%20Power%20Plants%20Design.pdf) | Safety of Nuclear Power Plants: Design | 2016 | 9789201093158 |
| [SSG-40](https://www-pub.iaea.org/MTCD/Publications/PDF/Pub1719web-23976404.pdf) | Predisposal Management of Radioactive Waste from Nuclear Power Plants and Research Reactors | 2016 | 9789201098153 |
| [SSG-68](https://www-pub.iaea.org/MTCD/Publications/PDF/PUB1968_web.pdf) | Design of Nuclear Installations Against External Events Excluding Earthquakes | 2021 | 9789201360212 |
| [NSS No. 7](https://www-pub.iaea.org/MTCD/Publications/PDF/Pub1347_web.pdf) | Nuclear Security Culture | 2008 | 9789201078087 |
| [NSS No. 13](https://pub.iaea.org/MTCD/publications/PDF/Pub1481_web.pdf) | Nuclear Security Recommendations on Physical Protection of Nuclear Material and Nuclear Facilities (INFCIRC/225/Revision 5) | 2011 | 9789201111104 |
| [NSS No. 20](https://www-pub.iaea.org/MTCD/Publications/PDF/Pub1590_web.pdf) | Objective and Essential Elements of a State's Nuclear Security Regime | 2013 | 9789201378101 |

The [extended inventory](ACQUISITION.md) keeps these 18 verified references separate. Six ISBN records matched the additional DOI snapshot. The local merged view also includes the twelve pilot editions missing from that snapshot.

## Search and registration

Use migrations 0001 through 0020 and the [service setup](FOUNDATION_CHECKS.md#database-access). Set `ESKU_CATALOGUE_DSN` privately for a CATALOGUE login. The first command reads the [reviewed batch](../data/iaea/publications.jsonl) and registers all entries in one PostgreSQL transaction. A repeat inserts zero new records. An edition conflict rolls back the entire transaction.

```sh
python -m infrastructure.publications --import-pilot
python -m infrastructure.publications --find "safety case"
python -m infrastructure.publications --find "9789201045164"
```

The first search returns GSG-3, SSG-23 and IAEA-TECDOC-1814. The ISBN identifies GSR Part 2. Matching is literal and case-insensitive across the code, title, series and ISBN. It does not search publication contents. The original-source archive, knowledge graph and model jobs remain separate.

## Evidence and limits

The links above identify the source editions. We checked the bibliographic facts against IAEA publication and catalogue records, including the [standards register](https://nucleus.iaea.org/sites/committees/Policy%20Documents/status.pdf?ID=20) and [NSS-OUI](https://nucleus-apps.iaea.org/nss-oui/collections/publishedcollections). Crossref supplied additional bibliographic checks where available. Its [metadata policy](https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-metadata-license-information/) distinguishes factual records from abstracts. The pilot excludes abstracts. All 18 links returned HTTP 200 with a PDF media type on 2026-12-17. A link check cannot validate the entire file or establish reuse rights.

The copyright notices in [SF-1](https://www-pub.iaea.org/MTCD/publications/PDF/Pub1273_web.pdf#page=6), [GSR Part 2](https://gnssn.iaea.org/CSN/Relevant%20Documents/Safety%20Requirements/English/GSR%20Part%202.pdf#page=6) and [TECDOC-1814](https://www-pub.iaea.org/MTCD/Publications/PDF/TE-1814_web.pdf#page=6) direct reuse requests to the publisher. No permission for full-text collection, AI processing or redistribution has been recorded for these editions. Check the scope of each authorization before any of those operations. The [PDF adapter](PDF_IMPORT.md) has only processed separate test fixtures. A 2026-12-18 check of an isolated copy of the local catalogue applied migrations 0012 through 0017. The private [readiness command](PDF_BATCH.md#check-the-pilot) placed all 18 editions in the first priority tier. The 18 ISBN identities matched the reviewed batch. The database had no active PDF permits, no stored layouts and no IAEA claims. This check measured local records only. It made no acquisition request.

Each row contains a code, title, series, publisher, year, ISBN and source URL. The importer checks the ISBN, input limits and allowed link hosts. It rejects additional fields, duplicate JSON keys and conflicting edition data. It never opens a source link. Only trusted configuration controls the host list. The public catalogue role can read and insert citation rows. It cannot read the source tables or submit processing jobs.
