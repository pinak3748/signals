---
name: Local Model Setup Plan
overview: Set up Ollama locally, test it with sample prompts, and create the AI service integration code for message classification and task extraction.
todos:
  - id: install-ollama
    content: Install Ollama locally and pull a model (llama3 or mistral)
    status: pending
  - id: verify-ollama
    content: Verify Ollama is running and API is accessible at localhost:11434
    status: pending
    dependencies:
      - install-ollama
  - id: create-ai-service
    content: Create ai_service.py with Ollama client wrapper and basic connection test
    status: pending
    dependencies:
      - verify-ollama
  - id: implement-classification
    content: Implement message classification function with structured prompts
    status: pending
    dependencies:
      - create-ai-service
  - id: implement-task-extraction
    content: Implement task extraction function with prompt engineering
    status: pending
    dependencies:
      - create-ai-service
  - id: add-config
    content: Add Ollama configuration to config.py with environment variables
    status: pending
    dependencies:
      - create-ai-service
  - id: test-service
    content: Create test script to verify AI service works with sample messages
    status: pending
    dependencies:
      - implement-classification
      - implement-task-extraction
---

# Local Model Setup Plan

## Overview

Set up Ollama to run locally, verify it works with test prompts, and create the Python AI service that will integrate with Ollama for message classification and task extraction.

## Steps

### 1. Install and Configure Ollama

**Installation:**

- Download and install Ollama from https://ollama.ai
- Verify installation: `ollama --version`
- Pull a suitable model (recommended: `llama3` or `mistral` for good balance of performance/size)
  - `ollama pull llama3` (or `mistral`, `phi3` for smaller models)

**Verification:**

- Test basic prompt: `ollama run llama3 "Hello, how are you?"`
- Verify Ollama API is accessible at `http://localhost:11434`

### 2. Create AI Service Module

**File Structure:**

```
backend/
├── app/
│   ├── services/
│   │   ├── __init__.py
│   │   └── ai_service.py    # Ollama integration
│   └── config.py             # Configuration
```

**AI Service Features** (`app/services/ai_service.py`):

- Ollama client wrapper using `httpx` for async requests
- Message classification function (determines message type)
- Actionability detection (reply needed, task needed, both, none)
- Task extraction (generates task title and description)
- Priority determination (based on sender type and content)
- Error handling and retry logic

**Configuration** (`app/config.py`):

- `OLLAMA_BASE_URL` (default: http://localhost:11434)
- `OLLAMA_MODEL` (default: llama3)
- `OLLAMA_TIMEOUT` (default: 30 seconds)

### 3. Test the AI Service

Create a test script to verify:

- Connection to Ollama
- Message classification accuracy
- Task extraction quality
- Response format validation

**Test Cases:**

- Client message requiring reply
- Internal update message
- Action item extraction
- Noise filtering (test with "okay", "thanks")

## Implementation Details

### AI Service Interface

The service will expose:

- `classify_message(message: str, sender_type: str) -> dict` - Returns classification and actionability
- `extract_task(message: str, context: dict) -> dict` - Returns task title and description
- `determine_priority(classification: dict, sender_type: str) -> str` - Returns priority level

### Prompt Engineering

**Classification Prompt:**

```
Analyze this message and classify it. Return JSON with:
- type: one of [action_request, decision, update, question, complaint, bug_report, information, irrelevant]
- requires_reply: boolean
- requires_task: boolean
- urgency: [low, medium, high, critical]
```

**Task Extraction Prompt:**

```
Extract an actionable task from this message. Return JSON with:
- title: concise task title
- description: detailed description
- suggested_assignee: [pm, dev, qa, designer, unassigned]
```

## Dependencies

Add to `requirements.txt`:

- `httpx` - Async HTTP client for Ollama API
- `pydantic` - For response validation (if not already included)

## Success Criteria

- Ollama installed and running locally
- Can pull and run a model successfully
- AI service can connect to Ollama API
- Classification returns structured JSON responses
- Task extraction produces reasonable results
- Error handling works for connection failures