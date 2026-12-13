# Synthetic shadow traffic · WP01

**Purpose** Verify host authority and request, response and feedback compatibility. The six fixed records in [the comparison](../../contracts/fixtures/host-comparison.json) come from [the scenario generator](../../alpha/host.py) and [synthetic seed](../../contracts/fixtures/host.json). Both paths use identical traffic. Outcomes and recommendations are prescribed independently. No outcome is a fraud label. No model runs or production transfers occur.

**Rights and lifecycle**

| Material | Alpha use | Required before external use |
|---|---|---|
| Synthetic fixture data | Local schema checks and reproducibility only. No personal records. Reset the test namespace after each run. | Product and data review of any new distribution |
| External datasets, feeds, labels or user evidence | BLOCKED. No download or training. Keep APP, ATO, recipient, content, AML and dispute targets separate. | Data steward verifies provenance, consent or license, scope, retention, deletion and redistribution |
| Test code and dependencies | Local build using versioned Python, Maven and npm manifests | Review upstream licenses, notices and redistribution terms for the selected package versions |
| Research code and pretrained weights | BLOCKED for experiments pending source, task and license review | WP03/06/07/13 record checksums, permitted derivatives, hardware, costs and reproducibility. Verify GADBench separately before E03–E10 |
| Hosted models, bank services and external providers | BLOCKED. No outgoing customer payloads or inference calls | Security and provider review of agreement, region, retention, deletion, cost ceiling and model access |

Do not infer prevalence, productivity, loss avoided or efficiency from the fixture. If a record changes, rerun both paths and inspect the traffic digest before accepting any comparison.
