# Sentellent Agent - Chief of Staff AI Assistant

A personal AI assistant that integrates with Google Workspace (Gmail & Calendar) to help manage your day. Built for the Sentellent Hiring Challenge.

## Live Demo

🌐 **https://d13ay51ttrdij8.cloudfront.net**

## Features

### ✅ Implemented

| Feature | Description |
|---------|-------------|
| **Google OAuth** | Secure login with Google account |
| **Gmail Integration** | Read inbox, send emails, create drafts |
| **Calendar Integration** | View events, create new events |
| **Dynamic Memory** | Learns preferences from chat (e.g., "I hate 9am meetings") |
| **Auto Event Creation** | Extracts dates from emails and creates calendar events |
| **LLM Integration** | Answers general questions via OpenRouter (free models) |
| **AWS Deployment** | ECS Fargate, CloudFront, ALB |
| **CI/CD Pipeline** | GitHub Actions auto-deploy on push |
| **Terraform IaC** | Infrastructure as Code for AWS resources |

### Memory System

The agent extracts and remembers information from:

1. **Chat Messages**: "I prefer morning meetings" → Stored as preference
2. **Email Content**: Detects dates, deadlines, important info → Auto-creates events
3. **User Context**: Retrieves stored memories when generating responses

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Frontend** | Next.js 14, TypeScript, Tailwind CSS, NextAuth.js |
| **Backend** | FastAPI, Python 3.10, SQLAlchemy (async) |
| **Database** | SQLite (persistent memory & chat history) |
| **LLM** | OpenRouter API (Gemma, Nemotron - free models) |
| **Auth** | Google OAuth 2.0 |
| **Cloud** | AWS ECS Fargate, ALB, CloudFront, ECR |
| **DevOps** | Docker, Terraform, GitHub Actions |

## Architecture

```
                         ┌─────────────────────────────────┐
                         │           USERS                 │
                         └───────────────┬─────────────────┘
                                         │
                                         ▼
                         ┌─────────────────────────────────┐
                         │   CloudFront (HTTPS + CDN)      │
                         │   d13ay51ttrdij8.cloudfront.net │
                         └───────────────┬─────────────────┘
                                         │
              ┌──────────────────────────┴──────────────────────────┐
              │                                                      │
              ▼                                                      ▼
   ┌─────────────────────┐                            ┌─────────────────────┐
   │  Frontend (Next.js) │                            │  Backend (FastAPI)  │
   │  ECS Fargate :3000  │                            │  ECS Fargate :8000  │
   └─────────────────────┘                            └──────────┬──────────┘
                                                                 │
                    ┌────────────────────────────────────────────┼────────────────┐
                    │                        │                   │                │
                    ▼                        ▼                   ▼                ▼
           ┌──────────────┐        ┌──────────────┐     ┌──────────────┐  ┌──────────────┐
           │   SQLite     │        │  OpenRouter  │     │  Gmail API   │  │ Calendar API │
           │  (Memory)    │        │  (LLM)       │     │              │  │              │
           └──────────────┘        └──────────────┘     └──────────────┘  └──────────────┘
```

## Project Structure

```
sentellent-agent/
├── backend/
│   ├── main.py              # FastAPI endpoints
│   ├── agent.py             # SmartAgent - core AI logic
│   ├── memory.py            # MemoryManager & ChatHistoryManager
│   ├── google_client.py     # Gmail & Calendar API clients
│   ├── database.py          # SQLAlchemy models
│   ├── config.py            # Environment configuration
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx            # Landing page
│   │   │   └── api/auth/           # NextAuth endpoints
│   │   └── components/
│   │       └── ChatInterface.tsx   # Main chat UI
│   ├── package.json
│   └── Dockerfile
│
├── terraform/                # Infrastructure as Code
│   ├── main.tf              # AWS resources (VPC, ECS, ALB, CloudFront)
│   ├── variables.tf
│   ├── outputs.tf
│   └── README.md
│
├── .github/workflows/
│   └── deploy.yml           # CI/CD pipeline
│
└── docker-compose.yml       # Local development
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/chat` | POST | Main chat endpoint |
| `/context/{user_id}` | GET | Get user memories & history |
| `/memory` | POST | Store memory manually |
| `/memory/{user_id}` | GET | Get all memories |
| `/memory/{user_id}/{key}` | DELETE | Delete specific memory |
| `/gmail/recent` | GET | Fetch recent emails |
| `/gmail/email/{id}` | GET | Get full email content |
| `/calendar/upcoming` | GET | Get upcoming events |
| `/calendar/event` | POST | Create calendar event |
| `/email/send` | POST | Send email |
| `/email/draft` | POST | Create email draft |

## Quick Start

### Local Development

```bash
# Clone repository
git clone https://github.com/AKIL3333/sentellent-agent.git
cd sentellent-agent

# Backend
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env      # Edit with your API keys
uvicorn main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
cp .env.example .env.local  # Edit with your keys
npm run dev
```

### Docker Compose

```bash
docker-compose up --build
```

Access at: http://localhost:3000

## Deployment

### AWS Infrastructure

The app is deployed on AWS:

| Service | Resource |
|---------|----------|
| **Compute** | ECS Fargate (2 services) |
| **Load Balancer** | Application Load Balancer |
| **CDN** | CloudFront Distribution |
| **Container Registry** | ECR |
| **Logging** | CloudWatch Logs |

### CI/CD Pipeline

Push to `main` triggers automatic deployment:

1. **Test** - Verify builds
2. **Build** - Docker images → ECR
3. **Deploy** - Update ECS services
4. **Invalidate** - Clear CloudFront cache

### GitHub Secrets Required

| Secret | Description |
|--------|-------------|
| `AWS_ACCESS_KEY_ID` | AWS IAM access key |
| `AWS_SECRET_ACCESS_KEY` | AWS IAM secret key |
| `CLOUDFRONT_DISTRIBUTION_ID` | CloudFront distribution ID |

## Why Custom Agent Instead of LangGraph?

We chose a custom Python implementation over LangGraph for:

| Aspect | LangGraph | Custom Agent |
|--------|-----------|--------------|
| **LLM Calls** | 3-4 per request (routing, intent, action, response) | 0-1 per request |
| **Cost** | ~$0.12/request (GPT-4) | ~$0.03/request |
| **Latency** | Higher (graph parsing + multiple LLM calls) | Lower (direct function calls) |
| **Complexity** | Graph-based state machine | Simple if/else routing |
| **Debugging** | Complex graph execution logs | Standard Python stack traces |

**Our workflow is linear** - classify intent → execute action → return response. No complex branching or multi-agent coordination needed.

## Environment Variables

### Backend
```env
GOOGLE_CLIENT_ID=xxx
GOOGLE_CLIENT_SECRET=xxx
OPENAI_API_KEY=sk-or-xxx      # OpenRouter key (starts with sk-or-)
GEMINI_API_KEY=AIza...        # Fallback
```

### Frontend
```env
NEXTAUTH_URL=https://your-domain.com
NEXTAUTH_SECRET=random-secret
GOOGLE_CLIENT_ID=xxx
GOOGLE_CLIENT_SECRET=xxx
```

## Screenshots

### Chat Interface
- Check inbox with auto-date extraction
- View calendar events
- Create events and drafts
- Memory panel showing stored preferences

## Author

Built by **Akil S** for the Sentellent Hiring Challenge (Full Stack AI SDE Intern)

## License

MIT License
