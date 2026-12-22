# CareerPilot engineering handbook

Start with the outcome you want to reproduce. Each guide links to the implementation it describes.

| If you are… | Start here | You should be able to… |
| --- | --- | --- |
| Running the app for the first time | [Onboarding](getting-started.md) | Start four services, select Qwen and verify a source |
| Presenting the project | [Video demo (1:51)](https://saikirandusa.github.io/CareerPilot/demo.html), [interactive playbook](https://saikirandusa.github.io/CareerPilot/playbook.html) and [UML atlas](uml.md) | Walk through a lesson, a document question and a whole-file summary |
| Reviewing the design | [Architecture](architecture.md) | Trace state, service boundaries, data ownership and trade-offs |
| Changing chat behavior | [Frontend](frontend.md) | Follow the React lifecycle from draft through reload |
| Adding an endpoint or graph node | [Backend](backend.md) | Inspect API shapes, graph branches and PostgreSQL transactions |
| Improving search quality | [Retrieval and parsing](retrieval.md) | Reconstruct chunks, inspect ranking and check citations |
| Tuning inference | [Models and integrations](models.md) | Distinguish model roles, prompt budgets, timeouts and routing |
| Maintaining a running instance | [Operations](operations.md) | Test, diagnose, recover metadata and manage persistent data |

## A guided code reading

Start at [ChatWorkspace](../apps/web/src/components/chat/ChatWorkspace.tsx). Follow [useChat](../apps/web/src/hooks/use-chat.ts) into [the client](../apps/web/src/lib/api-client.ts), [chat endpoints](../services/api/app/api/v1/chat.py) and [turn_events](../services/api/app/services/chat.py). Read [graph.py](../services/api/app/agents/graphs/learning/graph.py) before [nodes.py](../services/api/app/agents/graphs/learning/nodes.py). Compare [role retrieval](../services/api/app/rag/retrieval.py) with [document answers](../services/api/app/rag/documents.py). End at [the model gateway](../services/api/app/models/gateway.py) and [repository](../services/api/app/db/repository.py).

The guides describe the checked-in code. The [original design](../PROJECT_DESIGN.md) captures a broader product roadmap. For a demo, use [the sample workshop file](examples/workshop.txt) and avoid personal documents.

[Back to the project](../README.md)
