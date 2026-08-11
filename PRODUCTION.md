# financial-statements-corpus-10k

2,000 company financial statements with revenue, expenses, and ratios

## Quick Start

```bash
npm install && python scripts/generate.py
cp .env.example .env
# Edit .env with your credentials
npm run dev
```


## Tools

- **query** — Query statements by company, year, or metric
- **stats** — Get financial statistics and ratio distributions

## Docker

```bash
docker build -t financial-statements-corpus-10k .
docker run -p 8080:8080 --env-file .env financial-statements-corpus-10k
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
