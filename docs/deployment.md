# Guía de despliegue — Contact API (api.nyoholding.com)

Esta guía cubre desde cero hasta producción: DNS en Namecheap, VPS Ubuntu/Debian, Docker, Nginx, SSL y Mailcow ya existente.

> **Supuestos:**
> - Tienes un VPS Ubuntu/Debian con acceso `root` o `sudo`.
> - El dominio `nyoholding.com` está registrado en **Namecheap**.
> - **Mailcow** ya está corriendo en algún host (propio VPS Mailcow o el mismo) y tienes credenciales SMTP válidas.
> - El repo local ya tiene un commit inicial en `main`.

---

## 0. Convenciones

| Variable en la guía     | Valor de ejemplo                       |
|-------------------------|----------------------------------------|
| IP pública del VPS app  | `203.0.113.10`                         |
| Hostname del VPS app    | `app.nyoholding.com`                   |
| Host de Mailcow SMTP    | `mail.nyoholding.com`                  |
| Usuario sudo            | `nyo`                                  |
| Path en el servidor     | `/srv/contact-api`                     |

Sustituye estos valores por los tuyos reales.

---

## 1. Crear el repositorio privado en GitHub y subir el código

1. Entra a https://github.com/new
2. **Repository name:** `contact-api`
3. **Visibility:** `Private`
4. **Initialize:** NO marques `README`/`.gitignore`/`license` (ya existen localmente).
5. Click **Create repository**.
6. Copia la URL SSH (`git@github.com:TU_USUARIO/contact-api.git`) o HTTPS.

Desde tu máquina local (en el directorio del repo):

```bash
cd "C:/Users/dazad/OneDrive/Documentos/Nyo_holding/contact-api"

# Revisa que el commit inicial existe
git log --oneline

# Agrega el remoto (usa SSH si ya tienes llave configurada, si no, HTTPS con PAT)
git remote add origin git@github.com:TU_USUARIO/contact-api.git
# o: git remote add origin https://github.com/TU_USUARIO/contact-api.git

git push -u origin main
```

Si usas HTTPS, GitHub te pedirá un **Personal Access Token** (PAT) en lugar de contraseña.
Crea uno en https://github.com/settings/tokens (scope `repo`).

---

## 2. Crear el subdominio `api.nyoholding.com` en Namecheap

1. Entra a https://ap.www.namecheap.com/Domains/DomainList
2. Click en **Manage** sobre `nyoholding.com`.
3. Pestaña **Advanced DNS**.
4. Click **Add New Record**:

   | Type  | Host | Value             | TTL       |
   |-------|------|-------------------|-----------|
   | A     | api  | `203.0.113.10`    | Automatic |

5. **Save All Changes**.
6. Verifica la propagación (5–30 min):

   ```bash
   # desde tu máquina local
   nslookup api.nyoholding.com 1.1.1.1
   # o
   dig +short api.nyoholding.com @1.1.1.1
   ```

   Debe devolver la IP del VPS.

> Si tu VPS ya está detrás de **Cloudflare** (proxied), pon el registro en modo **DNS Only** (nube gris) mientras instalas el certificado SSL con Certbot. Después puedes activar el proxy si lo deseas.

---

## 3. Preparar el VPS (Ubuntu/Debian)

Accede por SSH:

```bash
ssh nyo@203.0.113.10
```

### 3.1 Actualizar el sistema

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y ca-certificates curl gnupg ufw fail2ban
```

### 3.2 Crear usuario no-root (si no existe)

```bash
sudo adduser nyo
sudo usermod -aG sudo nyo
# Copia tu llave pública SSH a /home/nyo/.ssh/authorized_keys
```

### 3.3 Firewall (ufw)

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp         # SSH — considera cambiar el puerto
sudo ufw allow 80/tcp         # HTTP (Let's Encrypt + redirect)
sudo ufw allow 443/tcp        # HTTPS
sudo ufw enable
sudo ufw status verbose
```

> **NO** abras el puerto `8000` al exterior — el contenedor FastAPI escucha solo en `127.0.0.1:8000` y se accede vía Nginx.

### 3.4 Endurecer SSH (opcional pero recomendado)

Edita `/etc/ssh/sshd_config`:

```
PermitRootLogin no
PasswordAuthentication no
```

Luego: `sudo systemctl restart ssh`

---

## 4. Instalar Docker + Docker Compose

```bash
# Quitar versiones viejas si existen
sudo apt remove -y docker docker-engine docker.io containerd runc 2>/dev/null

# Repositorio oficial de Docker
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
  sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# Permitir que tu usuario use Docker sin sudo
sudo usermod -aG docker nyo
newgrp docker

# Verificar
docker --version
docker compose version
```

---

## 5. Instalar Nginx + Certbot

```bash
sudo apt install -y nginx certbot python3-certbot-nginx
sudo systemctl enable --now nginx
```

---

## 6. Clonar el repositorio en el VPS

### 6.1 Autenticación a GitHub desde el VPS

**Opción A — SSH (recomendada para servidores)**

```bash
# Como usuario nyo
ssh-keygen -t ed25519 -C "nyo@app-server" -f ~/.ssh/id_ed25519 -N ""
cat ~/.ssh/id_ed25519.pub
```

Copia la llave pública y agrégala como **Deploy Key** en GitHub:
`https://github.com/TU_USUARIO/contact-api/settings/keys` → **Add deploy key** (marca Read-only si solo vas a hacer `pull`).

**Opción B — HTTPS con Personal Access Token** (más simple, menos segura)

Crea un PAT en GitHub con scope `repo` y úsalo como contraseña cuando `git clone` lo pida.

### 6.2 Clonar

```bash
sudo mkdir -p /srv
sudo chown nyo:nyo /srv
cd /srv
git clone git@github.com:TU_USUARIO/contact-api.git
cd contact-api
```

---

## 7. Configurar `.env`

```bash
cp .env.example .env
nano .env
```

Edita con valores reales:

```ini
APP_NAME=N&O Holding Contact API
DATABASE_URL=sqlite:///./data/contact_leads.db
ALLOWED_ORIGIN=https://nyoholding.com,https://www.nyoholding.com

SMTP_HOST=mail.nyoholding.com
SMTP_PORT=587
SMTP_USER=comercial@nyoholding.com
SMTP_PASSWORD=CONTRASEÑA_REAL_DE_MAILCOW
SMTP_FROM=comercial@nyoholding.com
SMTP_USE_TLS=true

SALES_INBOX=comercial@nyoholding.com
RATE_LIMIT_PER_HOUR=5
```

> Si Mailcow está en el **mismo VPS**, usa `SMTP_HOST=127.0.0.1` y el puerto interno (típicamente `25` sin TLS desde localhost). Si está en otro VPS, deja `mail.nyoholding.com:587` con TLS.

Protege el archivo:

```bash
chmod 600 .env
```

---

## 8. Levantar el servicio con Docker Compose

```bash
cd /srv/contact-api
docker compose up --build -d
docker compose logs -f
```

Verifica que responde localmente:

```bash
curl -s http://127.0.0.1:8000/health
# {"status":"ok"}
```

También prueba el envío real con un payload válido:

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/leads \
  -H "Content-Type: application/json" \
  -d '{
    "full_name":"Prueba Despliegue",
    "email":"tu-correo-personal@gmail.com",
    "phone":"+57 300 000 0000",
    "service_interest":"ia-automatizacion",
    "project_brief":"Esta es una prueba de despliegue del API.",
    "website":""
  }'
```

Debes recibir `201 Created` y un correo debe llegar a `comercial@nyoholding.com` y a tu email de prueba.

---

## 9. Configurar Nginx como reverse proxy

Crea `/etc/nginx/sites-available/api.nyoholding.com`:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name api.nyoholding.com;

    # Tamaño máximo del cuerpo del request (los leads son chicos, pero dejamos margen)
    client_max_body_size 64k;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Connection        "";
        proxy_connect_timeout 10s;
        proxy_send_timeout    30s;
        proxy_read_timeout    30s;
    }
}
```

Activa el sitio y recarga:

```bash
sudo ln -s /etc/nginx/sites-available/api.nyoholding.com /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

Verifica por HTTP (todavía sin SSL):

```bash
curl -s http://api.nyoholding.com/health
# {"status":"ok"}
```

---

## 10. SSL con Let's Encrypt

```bash
sudo certbot --nginx -d api.nyoholding.com \
  --non-interactive --agree-tos -m admin@nyoholding.com --redirect
```

Certbot instalará el certificado, modificará automáticamente el server block de Nginx para escuchar en 443 con SSL y agregará el redirect 301 de HTTP a HTTPS.

Verifica:

```bash
curl -s https://api.nyoholding.com/health
# {"status":"ok"}
```

Renovación automática: Certbot instala un timer de systemd. Comprueba con:

```bash
sudo certbot renew --dry-run
```

---

## 11. Endurecimiento adicional (opcional pero recomendado)

- **fail2ban** ya quedó instalado. Configura un jail para Nginx:

  ```bash
  sudo tee /etc/fail2ban/jail.d/nginx.conf > /dev/null <<'EOF'
  [nginx-limit-req]
  enabled = true
  [nginx-botsearch]
  enabled = true
  EOF
  sudo systemctl restart fail2ban
  ```

- **Rate limit de Nginx** adicional en el server block (defensa en capa extra):

  ```nginx
  limit_req_zone $binary_remote_addr zone=api:10m rate=10r/m;

  server {
      # ...
      location / {
          limit_req zone=api burst=5 nodelay;
          proxy_pass http://127.0.0.1:8000;
          # ...
      }
  }
  ```

  Recarga: `sudo nginx -t && sudo systemctl reload nginx`

- **Logs estructurados**: el contenedor FastAPI escribe a stdout; `docker compose logs -f` te da todo. Para persistencia, monta un log driver si quieres integrarlo con Loki/journalctl.

---

## 12. Conectar el frontend (Astro)

En el repo `Pagina_web`, crea el archivo `.env` con la URL pública del API:

```bash
cd Pagina_web
cp .env.example .env
# edita .env
```

```ini
PUBLIC_CONTACT_API_URL=https://api.nyoholding.com
```

Rebuild y despliega el sitio estático. Verifica que el formulario envía y recibe `201 Created` desde producción.

> **CORS:** el API solo acepta orígenes listados en `ALLOWED_ORIGIN`. Si añades un dominio nuevo, edita `.env` del API y reinicia con `docker compose restart`.

---

## 13. Backups y operación

### 13.1 Respaldar los leads

El volumen Docker `contact_leads_data` contiene `data/contact_leads.db`. Respáldalo a diario con cron:

```bash
# Como usuario nyo
crontab -e
```

Agrega:

```
0 3 * * * docker run --rm -v contact_leads_data:/data -v /srv/contact-api/backups:/backup alpine tar czf /backup/contact_leads_$(date +\%F).tar.gz -C /data . && find /srv/contact-api/backups -name 'contact_leads_*.tar.gz' -mtime +30 -delete
```

Esto respalda a las 03:00 y mantiene 30 días.

### 13.2 Restaurar

```bash
docker compose down
docker run --rm -v contact_leads_data:/data -v /srv/contact-api/backups:/backup \
    alpine sh -c "rm -rf /data/* && tar xzf /backup/contact_leads_YYYY-MM-DD.tar.gz -C /data"
docker compose up -d
```

### 13.3 Logs en vivo

```bash
docker compose logs -f
```

### 13.4 Reiniciar tras cambio de `.env`

```bash
docker compose up -d --force-recreate
```

### 13.5 Actualizar el código desde GitHub

```bash
cd /srv/contact-api
git pull
docker compose up --build -d
docker compose logs -f
```

---

## 14. Verificación final

| Check                                                | Comando                                                     |
|------------------------------------------------------|-------------------------------------------------------------|
| Health local                                         | `curl -s http://127.0.0.1:8000/health`                      |
| Health público                                       | `curl -s https://api.nyoholding.com/health`                 |
| SSL válido                                           | `curl -vI https://api.nyoholding.com 2>&1 \| grep expire`   |
| CORS preflight                                       | ver abajo                                                   |
| Lead end-to-end desde el formulario del sitio        | llena el formulario real y revisa `comercial@nyoholding.com`|

Preflight CORS:

```bash
curl -s -i -X OPTIONS https://api.nyoholding.com/api/v1/leads \
  -H "Origin: https://nyoholding.com" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: content-type"
```

Debe responder `200` o `204` con el header `access-control-allow-origin: https://nyoholding.com`.

---

## 15. Checklist de despliegue (copiar y tachar)

- [ ] Repo privado creado en GitHub y `git push` exitoso.
- [ ] Registro A `api.nyoholding.com` agregado en Namecheap y propagado.
- [ ] VPS actualizado, `ufw` activo (22/80/443), usuario sudo no-root.
- [ ] Docker + Compose plugin instalados.
- [ ] Nginx + Certbot instalados.
- [ ] Repo clonado en `/srv/contact-api`.
- [ ] `.env` con credenciales Mailcow reales y `chmod 600`.
- [ ] `docker compose up --build -d` exitoso.
- [ ] `/health` responde localmente.
- [ ] Sitio Nginx creado y symlink en `sites-enabled`.
- [ ] `certbot --nginx` instaló SSL y el redirect.
- [ ] `https://api.nyoholding.com/health` responde.
- [ ] Preflight CORS devuelve el header correcto.
- [ ] Lead de prueba entregó correos (interno + confirmación al prospecto).
- [ ] Astro `.env` apunta a `https://api.nyoholding.com`.
- [ ] Cron de backup diario activo.
- [ ] fail2ban habilitado para Nginx.

---

## 16. Rollback

```bash
cd /srv/contact-api
git log --oneline                 # identifica el commit anterior
git checkout <commit-anterior>
docker compose up --build -d
```

Restaurar DB si hace falta con el procedimiento de la sección 13.2.
