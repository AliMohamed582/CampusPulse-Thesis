import os
import psycopg
from psycopg.rows import dict_row


def connect():
    if os.getenv('DATABASE_URL'):
        return psycopg.connect(os.environ['DATABASE_URL'], row_factory=dict_row, connect_timeout=10)
    # Keyword arguments safely support passwords containing URL-special characters.
    return psycopg.connect(host=os.getenv('POSTGRES_HOST', 'db'),
        port=int(os.getenv('POSTGRES_PORT', '5432')), dbname=os.getenv('POSTGRES_DB', 'giu'),
        user=os.getenv('POSTGRES_USER', 'giu'), password=os.environ['POSTGRES_PASSWORD'],
        sslmode=os.getenv('POSTGRES_SSLMODE', 'prefer'), connect_timeout=10, row_factory=dict_row)
