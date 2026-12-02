# Django eCommerce Application

A Django eCommerce application featuring vendor-managed stores, products,
shopping cart and checkout functionality, product reviews, a REST API,
and a Reddit feed integration.

## Technology

- Python 3.9+
- Django 4.2.30
- Django REST Framework 3.15.2
- MariaDB / MySQL
- PyMySQL
- Requests
- python-dotenv

## Repository

Personal GitHub repository: https://github.com/Mashanze/django-ecommerce-task19

This project will be published as a standalone repository on the author's
GitHub profile. The school submission repository is maintained separately.

## Installation

1. Clone the personal repository (once published):

   git clone https://github.com/Mashanze/django-ecommerce-task19.git

2. Enter the project directory:

   cd django-ecommerce-task19

3. Create and activate a virtual environment:

   `python3 -m venv .venv`

   `source .venv/bin/activate`

4. Install dependencies:

   `pip install -r requirements.txt`

5. Create your local environment file:

   `cp .env.example .env`

6. Set your database credentials and a secure Django secret key in `.env`.
7. Create the MariaDB database and user as described below.
8. Apply migrations:

   `python manage.py migrate`

9. Create an administrator:

   `python manage.py createsuperuser`

10. Start the development server:

    `python manage.py runserver`

Open http://127.0.0.1:8000/ in your browser. The Django admin is at
http://127.0.0.1:8000/admin/.

## Database configuration

The application uses MariaDB through PyMySQL.

Log in to the MariaDB shell:

    mysql -u root -p

Create the database using the name configured by `DB_NAME` in `.env`:

    CREATE DATABASE ecommerce_db
        CHARACTER SET utf8mb4
        COLLATE utf8mb4_unicode_ci;

Create a dedicated database user and grant access. Replace the example
password with a strong password, and use the same credentials in `.env`:

    CREATE USER 'ecommerce_user'@'127.0.0.1'
        IDENTIFIED BY 'CHANGE_THIS_PASSWORD';

    GRANT ALL PRIVILEGES ON ecommerce_db.*
        TO 'ecommerce_user'@'127.0.0.1';

    FLUSH PRIVILEGES;
    EXIT;

The example commands match the database name and username in `.env.example`.
If you use a different database username or host, update the SQL and `.env`
to match.

Do not recreate or overwrite an existing database containing application
data. Never commit `.env` or share database credentials.

## User groups

The application uses two groups:

- Vendors: users who manage stores and products.
- Buyers: users who use buyer functionality.

Create the groups through the Django shell:

    python manage.py shell

Then execute:

    from django.contrib.auth.models import Group
    Group.objects.get_or_create(name="Vendors")
    Group.objects.get_or_create(name="Buyers")

Assign an existing user to a group:

    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group
    User = get_user_model()
    user = User.objects.get(username="YOUR_USERNAME")
    user.groups.add(Group.objects.get(name="Vendors"))

Replace YOUR_USERNAME with the actual username. Use Buyers for a buyer
account.

## REST API

| Method | Endpoint | Description |
|---|---|---|
| GET, POST | /api/stores/ | List or create stores |
| GET, POST | /api/products/ | List or create products |
| GET | /api/reviews/ | List reviews |
| GET | /api/vendors/<vendor_id>/stores/ | List a vendor's stores |
| GET | /api/stores/<store_id>/products/ | List a store's products |
| GET | /api/vendors/<vendor_id>/reviews/ | List a vendor's reviews |

### Filters

- /api/stores/?vendor=1
- /api/products/?store=1
- /api/products/?vendor=1
- /api/reviews/?product=1
- /api/reviews/?vendor=1

Replace example IDs with actual database IDs.

### Pagination

API list endpoints use page-number pagination with a page size of 10.
Use ?page=2 to request the second page.

### Authentication and permissions

Django REST Framework uses its default SessionAuthentication and
BasicAuthentication classes.

API reads are public where configured. Creating stores and products
requires an authenticated user in the Vendors group. Vendors may only
add products to stores they own. The listed review API endpoints are
read-only.

Use HTTPS and appropriate security settings in production.

## Application routes

- / - Welcome page
- /register/ - Registration
- /login/ - Login
- /logout/ - Logout
- /cart/ - Shopping cart
- /cart/add/ - Add cart item
- /checkout/ - Checkout
- /stores/create/ - Create store
- /stores/edit/<store_id>/ - Edit store
- /stores/remove/<store_id>/ - Remove store
- /password-reset/ - Request password reset
- /reddit/ - Reddit feed

## Reddit integration

The Reddit helper retrieves recent posts from the Python subreddit.
It uses an HTTP timeout and handles request and response errors.

## Tests and validation

Run Django checks:

    python manage.py check

Check migrations:

    python manage.py makemigrations --check --dry-run

Run application tests:

    python manage.py test eCommerce

Check dependencies:

    python -m pip check

## Security

- Keep database credentials in .env.
- Do not commit .env, database files, or virtual environments.
- Use strong database credentials.
- Configure HTTPS and production security settings before deployment.
- Do not use Django's development server for production.

## API sequence diagram

The API sequence diagram documents vendor store and product creation,
store and vendor retrieval, and review retrieval flows.

- [View the sequence diagram (PDF)](api_sequence_diagram.pdf)
- [View the Mermaid source](api_sequence_diagram.mmd)
