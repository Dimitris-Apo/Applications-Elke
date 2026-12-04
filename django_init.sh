#!/bin/bash
# The port opens before PostgreSQL accepts connections, e.g. while it recovers
# after an unclean shutdown, so wait for a real connection
until python3 -c "import os, psycopg2; psycopg2.connect(host=os.environ['DB_HOST'], user=os.environ['DB_USER'], password=os.environ['DB_PASSWORD'], dbname=os.environ['DB_NAME']).close()" 2>/dev/null
do
  echo 'Waiting for data base to connect...'
  sleep 1
done

# Make migrations if required
if [ $MAKE_MIGRATIONS = "True" ]; then
  echo "Making migrations..."
  python3 /code/$DJANGO_PROJECT/manage.py makemigrations
fi

if [ $MIGRATE = "True" ]; then
  echo "Migrating database..."
  python3 /code/$DJANGO_PROJECT/manage.py migrate
fi

if [ $COLLECT_STATIC = "True" ]; then
  echo "Collecting static files..."
  python3 /code/$DJANGO_PROJECT/manage.py collectstatic --no-input

fi

#Does a superuser need to be created?
echo "Check for superuser..."
python3 /code/$DJANGO_PROJECT/manage.py createsuperuser --noinput

# start development server
python3 /code/$DJANGO_PROJECT/manage.py runserver 0.0.0.0:8000
