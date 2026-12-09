# Source attribution and data distribution

This project combines public data with independent analysis. It is not endorsed by any source organisation. No NHS logo, personal patient record, live flood feed or proprietary basemap is used.

| Source | Attribution and licence |
| --- | --- |
| OpenStreetMap | © OpenStreetMap contributors. [Copyright and attribution](https://www.openstreetmap.org/copyright). [Open Database Licence 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The original extract and derived road database are available under ODbL. |
| Environment Agency | Flood Map for Planning, [Flood Zones catalogue](https://environment.data.gov.uk/dataset/04532375-a198-476e-985e-0579a0a11b47), Open Government Licence v3.0. |
| Census 2021 TS001 | Adapted from data from the Office for National Statistics, via Nomis, licensed under OGL v3.0. [ONS terms](https://www.ons.gov.uk/help/terms-conditions). |
| ONS geography | Source: Office for National Statistics. Contains OS data © Crown copyright and database right. [ONS geography licence guidance](https://www.ons.gov.uk/methodology/geography/licences). The archived V3 original file URLs and hashes are retained; the current exact V3 catalogue page could not be retrieved. The general open-geography licence is OGL v3.0 unless otherwise stated. |
| NHS England | Organisation Data Service, epraccur and ebranchs. [ODS](https://digital.nhs.uk/services/organisation-data-service) publishes its data under OGL. |

[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Source-specific notices and exceptions continue to apply. ODbL applies to the OSM-derived database, not automatically to the original independent software. The release archive preserves the distinct source files rather than declaring all data to have one licence. The author's original software is licensed under [Apache 2.0](../LICENSE). This grant does not relicense source data, OSM-derived databases, third-party dependencies or their notices.

## Frozen study

The published input subset contains the original road, flood, Census and ODS files, local centroid derivative and source manifests. The three national V3 shapefile originals remain at the public archived source pinned to commit 68d38f0b4eb6d03e75575dcb390013b1335d270e. They are not republished as new permanent copies here because the specific archived catalogue notice was inaccessible. Restore those three files by their pinned URL and verify the nine-file source lock. A full source archive is included in the validated workflow package for offline reproduction. The public subset avoids dependence on expiring GitHub workflow artifacts, although the mirror must remain accessible unless the full archive has been retained.

The OSM-derived graph is provided separately as a gzip-compressed JSON database with attribution and licence metadata. It includes road weights, topology, source facility coordinates and Environment Agency-derived exposure values. The full report can be reproduced using the locked sources and documented code. Public screenshots contain visible map attribution or an adjacent credit in the README.
