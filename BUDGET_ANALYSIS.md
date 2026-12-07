# POS-SYS Budget Analysis: GH₵500/Month Deployment

## 💰 Budget Breakdown

**Total Budget:** GH₵500/month
**Exchange Rate:** ~GH₵15 per USD
**Equivalent USD Budget:** ~$33/month

---

## 📊 Cost Analysis (All DO + AWS S3)

### Option 1: All Digital Ocean + AWS S3 (Original Plan)

| Service | Monthly Cost (USD) | Monthly Cost (GH₵) |
|---------|-------------------|-------------------|
| **DO Droplet (s-2vcpu-4gb)** | $24 | GH₵360 |
| **DO Managed PostgreSQL** | $15 | GH₵225 |
| **AWS S3 (250GB)** | $5 | GH₵75 |
| **Domain (annual)** | $12/year | GH₵180/year (GH₵15/month) |
| **Total** | **$44/month** | **GH₵660/month** |

❌ **OVER BUDGET by GH₵160/month**

---

## ✅ Cost-Optimized Options Within Budget

### Option 2: Smaller Droplet + DO Managed PostgreSQL + AWS S3

| Service | Monthly Cost (USD) | Monthly Cost (GH₵) |
|---------|-------------------|-------------------|
| **DO Droplet (s-1vcpu-2gb)** | $12 | GH₵180 |
| **DO Managed PostgreSQL** | $15 | GH₵225 |
| **AWS S3 (250GB)** | $5 | GH₵75 |
| **Domain (annual)** | $12/year | GH₵15/month |
| **Total** | **$32/month** | **GH₵480/month** |

✅ **WITHIN BUDGET** (GH₵20 under)

**Performance:**
- 1 vCPU, 2GB RAM
- Can handle 20-30 concurrent users
- Good for 0-30 customers

---

### Option 3: Self-Hosted PostgreSQL on VPS (Recommended)

| Service | Monthly Cost (USD) | Monthly Cost (GH₵) |
|---------|-------------------|-------------------|
| **DO Droplet (s-2vcpu-4gb)** | $24 | GH₵360 |
| **PostgreSQL (on VPS)** | $0 | GH₵0 |
| **AWS S3 (250GB)** | $5 | GH₵75 |
| **Domain (annual)** | $12/year | GH₵15/month |
| **Total** | **$29/month** | **GH₵435/month** |

✅ **WITHIN BUDGET** (GH₵65 under)

**Performance:**
- 2 vCPU, 4GB RAM
- PostgreSQL on same VPS (with backups)
- Can handle 50-80 concurrent users
- Good for 0-50 customers

**Pros:**
- More powerful VPS
- Better performance
- Full control over database
- Still under budget

**Cons:**
- Manual database management
- Need to implement backups manually
- Database shares resources with app

---

### Option 4: All-in-One VPS (Most Cost-Effective)

| Service | Monthly Cost (USD) | Monthly Cost (GH₵) |
|---------|-------------------|-------------------|
| **DO Droplet (s-2vcpu-4gb)** | $24 | GH₵360 |
| **PostgreSQL (on VPS)** | $0 | GH₵0 |
| **Local Media Storage** | $0 | GH₵0 |
| **Domain (annual)** | $12/year | GH₵15/month |
| **Total** | **$24/month** | **GH₵375/month** |

✅ **WELL WITHIN BUDGET** (GH₵125 under)

**Performance:**
- 2 vCPU, 4GB RAM
- PostgreSQL and media on same VPS
- Can handle 50-80 concurrent users
- Good for 0-50 customers

**Pros:**
- Lowest cost
- Simplest setup
- Good performance
- GH₵125/month savings

**Cons:**
- Media stored on VPS (backup needed)
- Database shares resources with app
- VPS failure = data loss (need backups)

---

## 🎯 Recommended Strategy: Option 3 (Self-Hosted PostgreSQL)

### Why Option 3?

1. **Performance:** 2 vCPU, 4GB RAM is adequate for your target market
2. **Separation:** Database separate from app resources
3. **Scalability:** Can migrate to managed PostgreSQL later
4. **Cost:** GH₵435/month (GH₵65 under budget)
5. **Flexibility:** Full control over database configuration

### Architecture:

```
┌─────────────────────────────────────────────────────────────┐
│              Digital Ocean VPS (s-2vcpu-4gb)                  │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │                    Nginx (Port 80/443)                 │  │
│  └──────────────────────────────────────────────────────┘  │
│                          │                                 │
│  ┌──────────────────────────────────────────────────────┐  │
│  │                 Django Backend (Port 9000)           │  │
│  └──────────────────────────────────────────────────────┘  │
│                          │                                 │
│  ┌──────────────────┐ ┌──────────────────┐              │
│  │   PostgreSQL    │ │     Redis       │              │
│  │   (Local)       │ │   (Local)       │              │
│  └──────────────────┘ └──────────────────┘              │
└─────────────────────────────────────────────────────────────┘
                              │
         ┌────────────────────────────────────────────────┐
         │              External Services                  │
         │  ┌──────────┐ ┌──────────┐                    │
         │  │  AWS S3  │ │  Domain  │                    │
         │  │ (Media)  │ │  (DNS)   │                    │
         │  └──────────┘ └──────────┘                    │
         └────────────────────────────────────────────────┘
```

---

## 🛠️ Implementation: Option 3

### Step 1: Create Droplet

```bash
doctl compute droplet create pos-sys-app \
  --region nyc1 \
  --size s-2vcpu-4gb \
  --image ubuntu-22-04 \
  --ssh-keys your-ssh-key-fingerprint
```

**Cost:** $24/month = GH₵360

### Step 2: Install PostgreSQL Locally

```bash
# SSH into droplet
ssh root@your-droplet-ip

# Install PostgreSQL
apt update
apt install -y postgresql postgresql-contrib

# Start PostgreSQL
systemctl start postgresql
systemctl enable postgresql

# Create database and user
sudo -u postgres psql
```

```sql
CREATE DATABASE pos_sys;
CREATE USER pos_sys_user WITH PASSWORD 'your_secure_password';
GRANT ALL PRIVILEGES ON DATABASE pos_sys TO pos_sys_user;
\q
```

**Cost:** $0

### Step 3: Configure Docker Compose

**docker-compose.yaml:**
```yaml
version: '3.8'

services:
  nginx:
    build: ./nginx
    container_name: pos_nginx
    restart: always
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - static_volume:/app/staticfiles:ro
      - media_volume:/app/media:ro
      - certbot_data:/var/www/certbot:ro
    depends_on:
      - backend
    networks:
      - web_net

  backend:
    build: .
    container_name: pos_backend
    restart: always
    env_file:
      - ./.env.prod
    expose:
      - "9000"
    volumes:
      - static_volume:/app/staticfiles
      - media_volume:/app/media
    depends_on:
      - redis
    networks:
      - web_net
      - db_net

  redis:
    image: redis:7-alpine
    container_name: pos_redis
    restart: always
    command: ["redis-server", "--appendonly", "yes"]
    ports:
      - "127.0.0.1:6379:6379"
    volumes:
      - redis_data:/data
    networks:
      - db_net

networks:
  db_net:
    driver: bridge
  web_net:
    driver: bridge

volumes:
  redis_data:
  static_volume:
  media_volume:
  certbot_data
```

### Step 4: Configure Environment Variables

**.env.prod:**
```bash
# Local PostgreSQL
POSTGRES_HOST=host.docker.internal
POSTGRES_DB=pos_sys
POSTGRES_USER=pos_sys_user
POSTGRES_PASSWORD=your_secure_password
POSTGRES_PORT=5432

# Local Redis
REDIS_URL=redis://redis:6379/0

# AWS S3
AWS_ACCESS_KEY_ID=your-aws-access-key
AWS_SECRET_ACCESS_KEY=your-aws-secret-key
AWS_STORAGE_BUCKET_NAME=pos-sys-media
AWS_S3_REGION_NAME=us-east-1
AWS_S3_ENDPOINT_URL=https://s3.amazonaws.com

# Django
DJANGO_SECRET_KEY=your-very-secret-key-change-this
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=your-domain.com,www.your-domain.com
DJANGO_SETTINGS_MODULE=config.settings.production

# Email
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=noreply@your-domain.com
```

### Step 5: Set Up Automated Backups

```bash
# Install backup script
cat > /usr/local/bin/backup-db.sh << 'EOF'
#!/bin/bash
DATE=$(date +%Y%m%d)
BACKUP_DIR="/backups"
mkdir -p $BACKUP_DIR

# Backup PostgreSQL
docker exec postgres pg_dump -U pos_sys_user pos_sys | gzip > $BACKUP_DIR/pos_sys_$DATE.sql.gz

# Keep only last 7 days
find $BACKUP_DIR -name "pos_sys_*.sql.gz" -mtime +7 -delete
EOF

chmod +x /usr/local/bin/backup-db.sh

# Add to crontab (daily at 2 AM)
crontab -e
# Add: 0 2 * * * /usr/local/bin/backup-db.sh
```

### Step 6: Purchase Domain

**Recommended:** Namecheap or GoDaddy
- **Cost:** $10-12/year = GH₵150-180/year
- **Monthly equivalent:** ~GH₵15/month

**Alternative:** .gh domain (if targeting Ghana specifically)
- **Cost:** ~$25/year = GH₵375/year
- **Monthly equivalent:** ~GH₵31/month

---

## 📊 Cost Summary: Option 3

| Item | Monthly Cost (USD) | Monthly Cost (GH₵) |
|------|-------------------|-------------------|
| DO Droplet (s-2vcpu-4gb) | $24 | GH₵360 |
| PostgreSQL (local) | $0 | GH₵0 |
| Redis (local) | $0 | GH₵0 |
| AWS S3 (250GB) | $5 | GH₵75 |
| Domain (annual) | $12/year | GH₵15/month |
| **Total** | **$29/month** | **GH₵435/month** |

**Budget Remaining:** GH₵65/month

---

## 🚀 Scaling Path (When Budget Allows)

### Phase 2: Migrate to Managed PostgreSQL

**When you reach 50+ customers:**

| Service | Monthly Cost (USD) | Monthly Cost (GH₵) |
|---------|-------------------|-------------------|
| DO Droplet (s-2vcpu-4gb) | $24 | GH₵360 |
| DO Managed PostgreSQL | $15 | GH₵225 |
| AWS S3 | $5 | GH₵75 |
| Domain | GH₵15/month | GH₵15/month |
| **Total** | **$44/month** | **GH₵675/month** |

**Budget needed:** GH₵675/month (over current budget by GH₵175)

### Phase 3: Add Load Balancer

**When you reach 100+ customers:**

| Service | Monthly Cost (USD) | Monthly Cost (GH₵) |
|---------|-------------------|-------------------|
| 2x DO Droplets (s-2vcpu-4gb) | $48 | GH₵720 |
| DO Managed PostgreSQL | $15 | GH₵225 |
| DO Load Balancer | $12 | GH₵180 |
| AWS S3 | $5 | GH₵75 |
| Domain | GH₵15/month | GH₵15/month |
| **Total** | **$80/month** | **GH₵1,200/month** |

**Budget needed:** GH₵1,200/month

---

## 💡 Budget Optimization Tips

### 1. Save on Domain
- Use .com instead of .gh (GH₵180 vs GH₵375/year)
- Purchase during sales (often 50% off first year)
- Use Namecheap (cheaper than GoDaddy)

### 2. Optimize S3 Costs
- Start with less storage (100GB instead of 250GB)
- Implement lifecycle policies (move old files to Glacier)
- Use S3 Intelligent-Tiering for automatic cost optimization

### 3. Monitor VPS Usage
- Monitor CPU/RAM usage regularly
- Downgrade if underutilized
- Upgrade only when necessary

### 4. Use Free SSL (Let's Encrypt)
- Already included in your setup
- No additional cost
- Automatic renewal

### 5. Use DO Email Service
- More cost-effective than AWS SES for small volumes
- $0.80 per 1,000 emails
- Better integration with DO ecosystem

---

## 🎯 Final Recommendation

### **Start with Option 3: Self-Hosted PostgreSQL**

**Total Cost:** GH₵435/month
**Budget Remaining:** GH₵65/month

**What You Get:**
- ✅ 2 vCPU, 4GB RAM VPS
- ✅ Local PostgreSQL with automated backups
- ✅ Local Redis for caching
- ✅ AWS S3 for media storage
- ✅ Domain name
- ✅ SSL/TLS certificates
- ✅ Capacity for 50-80 concurrent users
- ✅ GH₵65/month buffer for unexpected costs

**When to Upgrade:**
- At 50+ customers: Migrate to DO Managed PostgreSQL (GH₵675/month)
- At 100+ customers: Add load balancer (GH₵1,200/month)

**Business Impact:**
- At GH₵435/month cost, with GH₵400/Enterprise plan pricing:
- Need only 2 Enterprise customers to break even
- 10 Enterprise customers = GH₵4,000/month revenue (GH₵3,565 profit)
- 50 Enterprise customers = GH₵20,000/month revenue (GH₵19,565 profit)

This gives you a solid foundation to start with room to grow, while staying well within your budget!
