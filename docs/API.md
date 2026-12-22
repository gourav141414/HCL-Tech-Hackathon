# API

The screens get everything from these addresses. All of them only read saved results, so nothing here can change the data.

| Address | Returns |
|---|---|
| `GET /api/health` | Whether results are ready, and their date |
| `GET /api/risks` | Products ranked by shortage, with each warehouse and delivery case. Filters: `product=P108`, `level=Critical` |
| `GET /api/forecasts/{product}` | Recent orders, the 14-day forecast with its range, the cases after a jump, supplier orders not yet received, and how the brief compares with the data (P101 only) |
| `GET /api/options/{product}` | Options, next steps and the most we can promise |
| `GET /api/promise/{product}` | Whether we can promise a quantity. Needs `warehouse`, `quantity` and `due` |
| `GET /api/ask` | A sourced answer. Needs `question`, up to 300 characters |
| `GET /api/evaluation` | Forecast accuracy, what we assumed, and how the methods compare |
| `GET /api/data-issues` | Problems found in the supplied data |

## Example

```bash
curl "http://localhost:8000/api/promise/P101?warehouse=WH-WEST&quantity=300&due=2026-10-04"
```

```json
{
  "quantity": 300,
  "warehouse_id": "WH-WEST",
  "due_by": "2026-10-04",
  "status": "transfer",
  "answer": "Yes, by moving 300 units from WH-NORTH.",
  "notes": ["Send 300 units from WH-NORTH by 29 Sep. An urgent transfer needs the logistics manager's approval."],
  "from_own_stock": 0,
  "by_transfer": 300,
  "sure": 440,
  "most": 1254
}
```

`sure` leaves out doubtful stock and `most` includes it. `status` is `yes`, `transfer`, `count` (count the doubtful stock first) or `no`.

## Errors

Each error has a `detail` that says what went wrong.

| Code | When |
|---|---|
| 404 | The product is not in the data, or it has no priority order at that warehouse |
| 422 | A value is missing or not allowed, such as a quantity of 0 or a date outside the forecast |
| 503 | No results yet. Run `make data` |

With the app running, http://localhost:8000/docs lists every field and lets you try each address. That page needs the internet.
