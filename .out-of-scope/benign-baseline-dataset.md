# Dataset with a benign baseline

This repository does not store or serve a third-party dataset of benign and hostile activity for Hunt practice. Splunk BOTS and OTRF Security-Datasets are examples of such datasets.

## Why this is out of scope

The [Honeynet](../live/hetzner/honeynet/CONTEXT.md) exists to attract real hostile traffic. A Hunt is SQL against the Corpus, and the Corpus holds telemetry from Honeynet sources only. A third-party dataset is not in the Corpus, so a query on it is not a Hunt.

Baselining, outlier detection and false-positive removal are useful skills that the Corpus cannot train. Practice of these skills needs a dataset and a query engine. It does not need infrastructure. DuckDB on a workstation can read a public dataset file directly.

Support in this repository would need a separate bucket, read access for the Hunt Host, a DuckDB secret and a set of views. Each part needs maintenance, and no part improves a Hunt on the Corpus.

The [Address Registry](../docs/adr/0024-the-address-registry-lives-outside-the-corpus.md) is not a precedent. It is also a third-party dataset, but it adds the owner and the country of an address to Corpus records.

Benign traffic that is generated toward the Honeypots is also out of scope. It would pollute the Corpus.

## Prior requests

- [#276](https://github.com/scottishwidow/scottishwidow-cloud-infrastructure/issues/276): "Honeynet: practise Hunts on a dataset with a benign baseline"
