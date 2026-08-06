# DATA VISUALIZATION AND CLEANING SOFTWARE

This software is a web application which will be use for creating dashboard using different varieties of visualizations. The user has the choice of cleaning the data before or after creating the dashboard board. Visualization a created automatically by the backend.

Users can choose to clean data before or after viewing analytics. Visualizations and statistical insights are generated automatically by the backend based on the user’s subscription tier.

## Goals

- Reduce time spent manually cleaning and exploring spreadsheet data
- Provide instant analytics after file upload
- Offer flexible cleaning as an optional step
- Support a simple and practical billing system suitable for the African market
- Deliver a clean, reliable, and easy-to-use experience

## Target Users

- Students
- Business analysts
- Operations and finance teams
- Data-curious professionals
- Small teams who work with messy CSV/Excel files

## Features

### 1. Authentication & Account Management

- Login / Logout
- Registration (admin-created or self-registration later)
- Forgot Password + OTP / Reset Password
- Account lockout after failed attempts (django-axes)
- Profile page (personal details, security settings)
- Active / Inactive account control

### 2. Subscription & Billing

- Three tiers: **Basic**, **Developer**, **Pro**
- Manual payment (upload proof → Admin approval)
- Paystack integration (cards + mobile money)
- USSD payment support (instructions + manual confirmation)
- Subscription status tracking
- Automatic tier update when payment is approved
- Billing history

### 3. File Upload & Management

- Upload CSV / XLSX files
- Tier-based file size limits
- File validation (MIME type, magic bytes, CSV injection protection)
- Store original file in object storage
- View list of all uploads
- View single upload details

### 4. Analytics (Core Feature)

- Automatic analytics generation after upload
- Tier-based analytics depth:
  - **Basic**: Descriptive statistics
  - **Developer**: + Correlation
  - **Pro**: Full statistical suite
- Interactive charts and visualizations
- Column profiling
- Data sample preview (before cleaning)

---

### 5. Data Cleaning (Optional Step)

- User can choose to “Clean Data”
- 11-step cleaning pipeline (background job)
- Cleaning report (what was changed)
- Store cleaned version of the file
- Before vs After comparison

---

### 6. Export & Download

- Download original file
- Download cleaned file
- Export analytics report
- PDF Analytical Dossier (Pro tier)
- CSV / JSON export

### 7. Dashboard

- Key metrics (total uploads, success/failed jobs, storage used)
- Recent uploads
- Subscription status & billing cycle
- Quick actions

### 8. System & Background Processing

- All heavy tasks run in background (Celery)
- Status polling every 5 seconds (with retries)
- Clear job statuses: Uploaded → Analyzing → Ready → Cleaning → Cleaned
- Error handling and retry mechanism

---

### 9. Admin Features

- User management
- Manual payment approval / rejection
- Tier assignment
- View uploads and system activity

---

### Summary by Priority

| Priority     | Features                                      |
|--------------|-----------------------------------------------|
| **Core**     | Upload → Analytics → Clean → Export           |
| **Important**| Billing (Manual + Paystack), Dashboard, Auth  |
| **Later**    | Advanced sharing, Teams, Full SSE, Dask       |

### AUTH LOGIC

1. User enters email and password
2. System validates credentials
3. System checks if account is active
4. System checks if account is locked
5. System checks subscription status
6. On success → User is logged in
7. On repeated failures → Account is temporarily locked

### UPLOAD LOGINC

1. User uploads file
   → Save original file to Object Storage (S3/MinIO)
   → Create Upload record (status = UPLOADED)
   → Trigger background job: generate_initial_analytics()

2. User lands on Upload Detail page
   → Sees basic analytics immediately (tier-dependent)
   → Can view sample of original data

3. User clicks “Clean Data”
   → Trigger background job: clean_data()
   → status = CLEANING → CLEANED
   → Store cleaned file in Object Storage
   → Update analytics with cleaned version

4. User can:
   - Download Original
   - Download Cleaned
   - Export / Generate full report (PDF)

### TECH STACK

- **Frontend:** Django Templates + Tailwind CSS + HTMX  
- **Backend:** Django 5  
- **API Layer:** Django REST Framework (only for dynamic/AJAX endpoints)  
- **Authentication:** django-allauth + django-axes  
- **Task Queue:** Celery + Redis  
- **Database:** PostgreSQL  
- **File Storage:** MinIO (development) / AWS S3 (production)  
- **Payments:** Paystack + Manual Payment  

### WHEN TO CREATE API

| Situation | Use DRF? | Recommendation |
| --------- | -------- | -------------- |
| "Normal page rendering (Dashboard, Upload list, Profile, Billing)" | No | Use Django Views + Templates |
| Form submissions that reload the page | No | Normal Django forms |
| "AJAX / dynamic updates (status polling, live progress)" | Yes | Use DRF |
| Mobile app or future SPA frontend | Yes | Use DRF |
| External integrations / webhooks | Yes | Use DRF |
| File upload with progress bar (JavaScript) | Yes | Use DRF |
| Charts that fetch data via JavaScript | Yes | Use DRF |

### 8. Out of Scope (v1)

- Real-time collaboration
- Complex team permissions
- Mobile native applications
- Advanced AI-based data transformation

### 9. Success Metrics

- Time from upload to first analytics < 30 seconds (for normal files)
- Successful cleaning rate > 90%
- Clear visibility of Original vs Cleaned data
- Simple and reliable payment approval process
