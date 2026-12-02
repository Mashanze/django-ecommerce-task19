
# eCommerce REST API Sequence Diagram

```mermaid
sequenceDiagram
    actor Vendor
    participant Client
    participant API as Django REST API
    participant Auth as Authentication & Permissions
    participant DB as Database

    Vendor->>Client: Submit store details
    Client->>API: POST /api/stores/
    API->>Auth: Check authentication and vendor group

    alt Authenticated vendor
        Auth-->>API: Permission granted
        API->>API: Validate store details

        alt Valid store details
            API->>DB: Create store for authenticated vendor
            DB-->>API: Store created
            API-->>Client: 201 Created with store data
        else Invalid store details
            API-->>Client: 400 Bad Request
        end
    else Unauthenticated user or non-vendor
        Auth-->>API: Permission denied
        API-->>Client: 403 Forbidden
    end

    Vendor->>Client: Submit product details and store ID
    Client->>API: POST /api/products/
    API->>Auth: Check authentication and vendor group

    alt Authenticated vendor
        Auth-->>API: Permission granted
        API->>API: Validate product details

        alt Valid product details
            API->>DB: Verify store ownership

            alt Store belongs to vendor
                DB-->>API: Ownership confirmed
                API->>DB: Create product
                DB-->>API: Product created
                API-->>Client: 201 Created with product data
            else Store belongs to another vendor
                DB-->>API: Ownership denied
                API-->>Client: 403 Forbidden
            end
        else Invalid product details
            API-->>Client: 400 Bad Request
        end
    else Unauthenticated user or non-vendor
        Auth-->>API: Permission denied
        API-->>Client: 403 Forbidden
    end

    Client->>API: GET /api/vendors/{id}/stores/
    API->>DB: Retrieve vendor stores
    DB-->>API: Store records
    API-->>Client: 200 OK with JSON data

    Client->>API: GET /api/stores/{id}/products/
    API->>DB: Retrieve store products
    DB-->>API: Product records
    API-->>Client: 200 OK with JSON data

    Client->>API: GET /api/reviews/
    API->>DB: Retrieve product reviews
    DB-->>API: Review records
    API-->>Client: 200 OK with JSON data

    Client->>API: GET /api/vendors/{id}/reviews/
    API->>DB: Retrieve reviews for vendor products
    DB-->>API: Review records
    API-->>Client: 200 OK with JSON data
```
