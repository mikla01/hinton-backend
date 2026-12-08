# HINTON Backend (*Hint On*)

**H**ealth · **I**nbox · **N**otes · **T**asks · **O**bsidian · **N**otifications

Multi-tenant, privacy-first personal assistant backend built with Django 5, DRF, Celery, PostgreSQL, and Redis. Shares `bet_network` and the **Hermes** AI Hub (`http://hermes:8100`) with SMITH while keeping its database, media, and user data 100% isolated.

## First-time setup (Linux server)

```bash
cd ~/hinton-backend
cp .env.example .env
nano .env
docker compose build hinton_backend
docker compose up -d
docker compose exec hinton_backend python manage.py createsuperuser
```

Grant owner invite role + generate your Telegram link token for `/vincular_hinton <token>`:

```bash
docker compose exec hinton_backend python manage.py shell -c "
from apps.accounts.models import User
from rest_framework.authtoken.models import Token
u = User.objects.get(username='mike')
u.invite_role = 'OWNER'
u.can_invite = True
u.save()
t, _ = Token.objects.get_or_create(user=u)
print('HINTON_API_TOKEN =', t.key)
"
```
