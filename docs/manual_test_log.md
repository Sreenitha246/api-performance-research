# Manual API Testing Log

## 1. Testing Environment

- **Application:** Product Management REST API
- **Framework:** FastAPI
- **Server:** Uvicorn
- **Database:** SQLite
- **Testing interface:** Swagger UI
- **Swagger UI URL:** `http://127.0.0.1:8000/docs`
- **Additional tool:** Terminal (`curl` and `sqlite3`)

## 2. Manual Testing Results

All tests were executed manually. The actual results matched the expected results.

### Group 1: CRUD Operations

| No. | Test Case | Method | Expected Result | Actual Result | Status |
|---|---|---|---|---|---|
| 1 | Health check | Swagger UI | 200 OK | 200 OK | PASS |
| 2 | List products when empty | Swagger UI | 200 OK, empty list | 200 OK, empty list | PASS |
| 3 | Create a product | Swagger UI | 201 Created | 201 Created | PASS |
| 4 | Create a second product | Swagger UI | 201 Created | 201 Created | PASS |
| 5 | List products | Swagger UI | 200 OK, two products | 200 OK, two products | PASS |
| 6 | Retrieve a product | Swagger UI | 200 OK | 200 OK | PASS |
| 7 | Update a product | Swagger UI | 200 OK, updated values | 200 OK, updated values | PASS |
| 8 | Verify updated product | Swagger UI | 200 OK, updated data persisted | 200 OK, updated data persisted | PASS |
| 9 | Delete a product | Swagger UI | 204 No Content | 204 No Content | PASS |
| 10 | Retrieve deleted product | Swagger UI | 404 Not Found | 404 Not Found | PASS |

### Group 2: Not Found and Invalid IDs

| No. | Test Case | Method | Expected Result | Actual Result | Status |
|---|---|---|---|---|---|
| 11 | Retrieve a nonexistent product (ID 999) | Swagger UI | 404 Not Found | 404 Not Found | PASS |
| 12 | Update a nonexistent product | Swagger UI | 404 Not Found | 404 Not Found | PASS |
| 13 | Delete a nonexistent product | Swagger UI | 404 Not Found | 404 Not Found | PASS |
| 14 | Delete the same product again | Swagger UI | 404 Not Found | 404 Not Found | PASS |
| 15 | Use a non-integer product ID (`abc`) | Terminal (`curl`) | 422 Unprocessable Entity | 422 Unprocessable Entity | PASS |

### Group 3: Input Validation

| No. | Test Case | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| 16 | Missing required price field | 422 | 422 | PASS |
| 17 | Missing multiple required fields | 422 | 422 | PASS |
| 18 | Zero product price | 422 | 422 | PASS |
| 19 | Negative product price | 422 | 422 | PASS |
| 20 | Negative quantity | 422 | 422 | PASS |
| 21 | Zero quantity | 201 | 201 | PASS |
| 22 | Empty product name | 422 | 422 | PASS |
| 23 | Whitespace-only product name | 422 | 422 | PASS |
| 24 | Price supplied as non-numeric text | 422 | 422 | PASS |
| 25 | Fractional quantity | 422 | 422 | PASS |
| 26 | Product name exceeding 100 characters | 422 | 422 | PASS |
| 27 | Invalid update data for a nonexistent product | 422 | 422 | PASS |

**Testing method:** Swagger UI was used for all tests in this group.

### Group 4: Query Parameter Validation

| No. | Test Case | Request | Expected Result | Actual Result | Status |
|---|---|---|---|---|---|
| 28 | Pagination limit | `GET /products?limit=1` | 200 OK, one product | 200 OK | PASS |
| 29 | Skip records | `GET /products?skip=1&limit=1` | 200 OK, second product | 200 OK | PASS |
| 30 | Zero limit | `GET /products?limit=0` | 422 | 422, validation message displayed | PASS |
| 31 | Excessively large limit | `GET /products?limit=5000` | 422 | 422, validation message displayed | PASS |
| 32 | Negative skip | `GET /products?skip=-1` | 422 | 422, validation message displayed | PASS |

**Testing method:** All query parameter tests were performed directly through Swagger UI.

### Group 5: Database Persistence

The database was inspected using SQLite:

```bash
sqlite3 products.db "SELECT id, name, price, quantity, category FROM products;"
```

The database records were compared with the data returned by the API.

The server was also stopped and restarted. The API was then used to retrieve the products again.

**Observed result:** The database records matched the API data, and the records remained available after restarting the server.

**Status: PASS**

## 3. Overall Test Summary

| Category | Tests | Result |
|---|---:|---|
| CRUD operations | 10 | Passed |
| Not found and invalid IDs | 5 | Passed |
| Input validation | 12 | Passed |
| Query parameter validation | 5 | Passed |
| Database persistence | 1 | Passed |
| **Total** | **33** | **Passed** |

*Note: The 33 entries include 32 numbered API test cases and one database persistence check.*

## 4. Conclusion

The manual testing phase verified the API's basic functionality, CRUD operations, error handling, input validation, query parameter validation, and database persistence.

All 32 numbered API test cases produced the expected results. The database persistence check also completed successfully.

Swagger UI provided an interactive interface for sending HTTP requests and examining response status codes and response bodies. The terminal was additionally used for the non-integer ID request and database inspection.

The results indicate that the API behaved as expected during the manual functional testing phase.