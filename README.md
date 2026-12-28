# AI Auto Dialer

### AI-Powered Outbound Calling & Lead Management Platform

**Developed during my internship at Cloud Inn Tech**

AI Auto Dialer is an AI-powered outbound calling and lead management platform designed to automate lead processing, calling workflows, call tracking, and AI-powered voice interactions.

The platform integrates CRM lead management, telephony services, and AI capabilities to simplify and streamline outbound sales operations.

---

## Project Demo & Deployment

| Resource | Link |
|---|---|
| **Demo Video** | [Watch Project Demonstration](https://drive.google.com/file/d/1stC_NTD2alh3qQkFFyt0MR76TAx_NXM0/view?usp=drive_link) |
| **Live Frontend Application** | [Open AI Auto Dialer](https://ai-auto-dialer-frontend.onrender.com/) |
| **Backend API** | [Open Backend](https://ai-auto-dialer-backend.onrender.com/) |
| **Swagger API Documentation** | [Explore API Documentation](https://ai-auto-dialer-backend.onrender.com/docs) |
| **Source Code** | [GitHub Repository](https://github.com/jaiswalritesh150-art/AI_Auto_Dialer) |

---

## Project Overview

AI Auto Dialer automates the outbound sales calling process, starting from lead ingestion and validation to call initiation, call tracking, and post-call processing.

It integrates:

- **Zoho CRM:** Lead management and webhook integration.
- **Exotel:** Outbound telephony integration.
- **Google Gemini:** AI-powered voice interaction and conversation intelligence.
- **PostgreSQL:** Persistent application data storage.

The application provides a web-based dashboard and REST APIs to manage and monitor calling workflows.

---

## Key Features

- CRM lead ingestion through Zoho CRM webhooks.
- Phone number validation and normalization.
- Automatic lead scoring and prioritization.
- Automated calling queue management.
- Outbound calling through Exotel.
- Mock telephony mode for development and testing.
- AI-powered voice interaction using Google Gemini.
- Call attempt tracking and status management.
- Retry handling and callback processing.
- Call transcript generation and conversation analysis.
- Call summarization and outcome detection.
- Post-call CRM updates.
- Sales analytics dashboard.
- REST API documentation using FastAPI Swagger.

---

## System Architecture

```text
              Zoho CRM
                  |
                  v
             Lead Webhook
                  |
                  v
           Lead Validation
                  |
                  v
             Lead Scoring
                  |
                  v
              Call Queue
                  |
                  v
                Dialer
                  |
                  v
        Telephony Integration
             /          \
            v            v
         Exotel       Mock Mode
            |
            v
      AI Voice Interaction
            |
            v
         Gemini AI
            |
            v
       Call Processing
            |
            v
      Call Intelligence
            |
       +----+-----+
       |          |
       v          v
   Call Result  Callback
       |          |
       +-----+----+
             |
             v
        Zoho CRM Update
             |
             v
      Dashboard Analytics
```

---

## Technology Stack

### Backend
- Python
- FastAPI
- SQLAlchemy
- PostgreSQL
- Pydantic

### Frontend
- React.js
- Vite
- JavaScript
- CSS

### AI & Integrations
- Google Gemini API
- Zoho CRM API
- Exotel Telephony API
- REST APIs
- Webhooks

### Infrastructure & Tools
- Docker
- PostgreSQL
- Render
- Git
- GitHub
- VS Code

---

## Project Structure

```text
AI_Auto_Dialer/
│
├── backend/
│   ├── app/
│   ├── crm/
│   ├── dialer/
│   ├── telephony/
│   ├── ai/
│   ├── models.py
│   ├── main.py
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   └── package.json
│
├── .env.example
├── .gitignore
├── LICENSE
└── README.md
```

---

## Application Workflow

1. **Lead Ingestion:** Leads are received through Zoho CRM webhooks.
2. **Lead Validation:** Lead information and phone numbers are validated.
3. **Lead Scoring:** Leads are prioritized for calling.
4. **Queue Management:** Eligible leads are added to the calling queue.
5. **Call Initiation:** The dialer initiates outbound calls through Exotel.
6. **AI Interaction:** Gemini powers AI-based voice interaction.
7. **Call Processing:** Call attempts, statuses, and outcomes are processed.
8. **Call Intelligence:** Conversation information is processed for summaries and insights.
9. **CRM Synchronization:** Relevant call results are updated in Zoho CRM.
10. **Analytics:** Calling activity is presented through the dashboard.

---

## Telephony Modes

### Live Mode

Live mode uses the Exotel API to initiate real outbound calls.

```env
TELEPHONY_MODE=live
```

It requires valid Exotel credentials, an approved account, a configured caller ID, and an authorized destination number.

### Mock Mode

Mock mode simulates the telephony workflow without placing real phone calls.

```env
TELEPHONY_MODE=mock
```

It is useful for local development, testing, and validating the call lifecycle.

---

## Live Deployment

**Frontend Application**

https://ai-auto-dialer-frontend.onrender.com/

**Backend API**

https://ai-auto-dialer-backend.onrender.com/

**Swagger API Documentation**

https://ai-auto-dialer-backend.onrender.com/docs

---

## Local Installation & Setup

### Prerequisites

- Python
- Node.js and npm
- PostgreSQL
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/jaiswalritesh150-art/AI_Auto_Dialer.git

cd AI_Auto_Dialer
```

### 2. Configure Environment Variables

Create a `.env` file using `.env.example` as a reference.

Example configuration:

```env
DATABASE_URL=your_database_url

GEMINI_API_KEY=your_gemini_api_key

ZOHO_CLIENT_ID=your_zoho_client_id
ZOHO_CLIENT_SECRET=your_zoho_client_secret
ZOHO_REFRESH_TOKEN=your_zoho_refresh_token

EXOTEL_API_KEY=your_exotel_api_key
EXOTEL_API_TOKEN=your_exotel_api_token
EXOTEL_ACCOUNT_SID=your_exotel_account_sid
EXOTEL_CALLER_ID=your_exotel_caller_id

TELEPHONY_MODE=mock
```

Never commit actual API keys, tokens, passwords, or `.env` files to GitHub.

### 3. Backend Setup

```bash
cd backend

python -m venv venv
```

Activate the virtual environment on Windows:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the backend:

```bash
python -m uvicorn app.main:app --reload
```

Backend URL:

```text
http://127.0.0.1:8000
```

Swagger Documentation:

```text
http://127.0.0.1:8000/docs
```

### 4. Frontend Setup

Open another terminal:

```bash
cd frontend

npm install

npm run dev
```

Configure the frontend API URL using the environment variable:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

For production deployment, configure it with the deployed backend URL.

---

## Main API Endpoints

| Module | Endpoint |
|---|---|
| Health Check | `/health` |
| Leads | `/api/v1/leads` |
| Zoho Webhook | `/api/v1/webhooks/zoho/lead` |
| Call Queue | `/api/v1/call-queue` |
| Call Attempts | `/api/v1/call-attempts` |
| Dashboard Stats | `/api/v1/dashboard/stats` |
| Process Next Call | `/api/v1/dialer/process-next` |
| Process Specific Call | `/api/v1/dialer/process/{queue_id}` |
| Call Result | `/api/v1/dialer/call-result` |
| AI Call | `/api/v1/telephony/ai-call/{queue_id}` |
| Callback Processing | `/api/v1/dialer/callback/process-due` |

For the complete interactive API reference, visit the [Swagger Documentation](https://ai-auto-dialer-backend.onrender.com/docs).

---

## Testing & Validation

The project supports testing of the following workflows:

- Backend API health checks.
- Lead creation and validation.
- Lead scoring and prioritization.
- Call queue creation.
- Mock telephony workflow.
- Call attempt tracking.
- Call result processing.
- Dashboard analytics.
- Frontend and backend connectivity.

Live telephony functionality can be demonstrated using a properly configured Exotel account and an authorized test number.

---

## Security

- API credentials are managed through environment variables.
- `.env` files are excluded from Git tracking.
- Sensitive credentials should never be committed to the repository.
- Production credentials should be configured through deployment environment settings.
- Live calling should only be performed with appropriate authorization and consent.

---

## Future Improvements

- Advanced call scheduling.
- Real-time call monitoring.
- Role-based authentication and authorization.
- Enhanced AI conversation memory.
- Advanced sales analytics.
- Background task processing using Redis and Celery.
- Improved CRM synchronization.
- Horizontal scaling for high-volume calling.

---

## Internship

Developed during my internship at **Cloud Inn Tech**.

This project provided practical experience in backend development, frontend integration, API development, CRM integration, telephony automation, and AI-powered application development.

## Author

**Ritesh Jaiswal**

B.Tech – Artificial Intelligence & Machine Learning

GitHub: https://github.com/jaiswalritesh150-art

---

## License

License information is subject to confirmation from Cloud Inn Tech.

The project license will be updated after obtaining the necessary authorization.
