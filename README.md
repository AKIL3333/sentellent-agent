# Sentellent Agent - Contextual Agentic AI Assistant

A personal AI assistant ("Chief of Staff") that learns and remembers user preferences through dynamic memory, built for the Sentellent Hiring Challenge.

## Tech Stack

- **Frontend**: Next.js 14 (React, TypeScript, Tailwind CSS)
- **Backend**: Python FastAPI with LangChain/LangGraph
- **Database**: SQLite (upgradeable to PostgreSQL/RDS)
- **Infrastructure**: AWS (ECS Fargate, ECR, ALB, VPC)
- **IaC**: Terraform
- **CI/CD**: GitHub Actions

## Project Structure

```
sentellent-agent/
├── frontend/                 # Next.js application
│   ├── src/
│   │   ├── app/             # Next.js app router
│   │   └── components/      # React components
│   ├── Dockerfile
│   └── package.json
├── backend/                  # FastAPI application
│   ├── main.py              # API endpoints
│   ├── agent.py             # LangGraph agent
│   ├── memory.py            # Memory management
│   ├── database.py          # Database models
│   ├── config.py            # Configuration
│   ├── Dockerfile
│   └── requirements.txt
├── infra/                    # Terraform IaC
│   ├── main.tf              # Main infrastructure
│   ├── variables.tf         # Variables
│   └── outputs.tf           # Outputs
├── .github/workflows/        # CI/CD
│   └── deploy.yml           # GitHub Actions workflow
├── docker-compose.yml        # Local development
└── README.md
```

## Features

### Phase 1 (Current) - Foundation
- [x] Chat interface with AI assistant
- [x] Dynamic memory extraction from conversations
- [x] Preference learning (e.g., "I hate 9 AM meetings")
- [x] Memory persistence in SQLite
- [x] Docker containerization
- [x] Terraform infrastructure skeleton
- [x] CI/CD pipeline skeleton

### Phase 2 (Planned) - Google Integration
- [ ] OAuth authentication
- [ ] Gmail API integration
- [ ] Google Calendar API integration
- [ ] Email reading and summarization

### Phase 3 (Planned) - Advanced Intelligence
- [ ] Long-term memory with vector storage
- [ ] Automatic fact extraction from emails
- [ ] Context-aware email drafting
- [ ] Meeting scheduling assistance

## Quick Start

### Prerequisites
- Docker and Docker Compose
- Node.js 20+ (for local frontend development)
- Python 3.10+ (for local backend development)
- OpenAI API key (optional - works with mock responses without it)

### Local Development with Docker

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/sentellent-agent.git
   cd sentellent-agent
   ```

2. **Set up environment variables**
   ```bash
   # Create .env file in root
   echo "OPENAI_API_KEY=your_openai_api_key_here" > .env
   ```

3. **Run with Docker Compose**
   ```bash
   docker-compose up --build
   ```

4. **Access the application**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Docs: http://localhost:8000/docs

### Local Development (Without Docker)

#### Backend
```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Create .env file
cp .env.example .env
# Edit .env and add your OpenAI API key

# Run the server
uvicorn main:app --reload --port 8000
```

#### Frontend
```bash
cd frontend

# Install dependencies
npm install

# Create .env.local
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local

# Run development server
npm run dev
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/chat` | POST | Chat with the AI assistant |
| `/context/{user_id}` | GET | Get user's stored context |
| `/memory/{user_id}` | GET | Get user's memories |
| `/memory` | POST | Store a memory |
| `/memory/{user_id}/{key}` | DELETE | Delete a memory |

### Chat Request Example
```json
POST /chat
{
  "message": "I hate 9 AM meetings",
  "user_id": "user123"
}
```

### Response
```json
{
  "response": "I've noted your preferences...",
  "extracted_preferences": [
    {
      "key": "dislike_meeting_time",
      "value": "9 am",
      "category": "meeting_time_dislike"
    }
  ]
}
```

## Infrastructure (AWS)

### Terraform Resources
- VPC with public/private subnets
- ECS Cluster (Fargate)
- ECR repositories for Docker images
- Application Load Balancer
- CloudWatch Log Groups
- IAM roles for ECS tasks

### Deploy to AWS

1. **Configure AWS credentials**
   ```bash
   export AWS_ACCESS_KEY_ID=your_access_key
   export AWS_SECRET_ACCESS_KEY=your_secret_key
   ```

2. **Initialize Terraform**
   ```bash
   cd infra
   terraform init
   ```

3. **Plan and Apply**
   ```bash
   terraform plan
   terraform apply
   ```

## CI/CD Pipeline

The GitHub Actions workflow (`deploy.yml`) handles:

1. **Test**: Runs on all pushes and PRs
   - Python import checks
   - Frontend build verification

2. **Build**: Runs on pushes to `main`
   - Builds Docker images
   - Pushes to Amazon ECR

3. **Deploy**: Runs after successful build
   - Updates ECS services
   - Waits for stable deployment

### Required GitHub Secrets
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `NEXT_PUBLIC_API_URL` (production API URL)

## Memory System

The agent extracts and stores preferences from conversations:

| Pattern | Example | Stored As |
|---------|---------|-----------|
| Time preferences | "I hate 9 AM meetings" | `dislike_meeting_time: 9 am` |
| Communication | "I prefer email" | `communication_preference: email` |
| Work style | "I work best in mornings" | `work_style: morning` |
| Project status | "Project X is delayed" | `project_x_status: delayed` |
| Explicit notes | "Remember that I'm on PTO next week" | `explicit_note: ...` |

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Browser   │────▶│   Next.js   │────▶│   FastAPI   │
│             │◀────│   Frontend  │◀────│   Backend   │
└─────────────┘     └─────────────┘     └──────┬──────┘
                                               │
                    ┌─────────────────────────┬┘
                    │                         │
              ┌─────▼─────┐           ┌───────▼───────┐
              │ LangGraph │           │    SQLite     │
              │   Agent   │           │   Database    │
              └─────┬─────┘           └───────────────┘
                    │
              ┌─────▼─────┐
              │  OpenAI   │
              │    LLM    │
              └───────────┘
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## License

MIT License

---

Built for the Sentellent Hiring Challenge - Full Stack AI SDE Intern
