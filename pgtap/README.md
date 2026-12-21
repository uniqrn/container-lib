## Usage

This image can be mounted as Image Volume:

```yaml
spec:
  template:
    spec:
      containers:
      - image: postgres:19
        volumeMounts:
        - name: pgtap
          mountPath: /opt/pgtap

      volumes:
      - name: pgtap
        image:
          reference: ghcr.io/uniqrn/lib/pgtap:19-1.3.4
```

Configure `extension_control_path` in `postgresql.conf`:

```
extension_control_path = '$system:/opt/pgtap/share'
```

Then enable the extension in PostgreSQL:

```sql
CREATE EXTENSION pgtap;
```


## License

This image contains [pgTAP](https://github.com/theory/pgtap) for PostgreSQL 19.

pgTAP is distributed under the
[PostgreSQL License](https://github.com/theory/pgtap/blob/main/README.md#copyright-and-license).
