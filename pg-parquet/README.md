## Usage

This image can be mounted as Image Volume:

```yaml
spec:
  template:
    spec:
      containers:
      - image: postgres:19
        volumeMounts:
        - name: pg-parquet
          mountPath: /opt/pg-parquet

      volumes:
      - name: pg-parquet
        image:
          reference: ghcr.io/uniqrn/lib/pg-parquet:19-0.6.2
```

pg_parquet requires preload with `postgresql.conf`:

```
extension_control_path = '$system:/opt/pg-parquet/share'
dynamic_library_path = '$libdir:/opt/pg-parquet/lib'
shared_preload_libraries = 'pg_parquet'
```


## License

This image contains [pg_parquet](https://github.com/CrunchyData/pg_parquet) for PostgreSQL 19.

pg_parquet is distributed under the
[PostgreSQL License](https://github.com/CrunchyData/pg_parquet/blob/main/LICENSE).
