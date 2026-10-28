# System Architecture

This document outlines the core architectural components of the Neural Warfare game engine.

## Master Architecture

```mermaid
flowchart TD
    Client[Game Client] --> Renderer[PyOpenGL Renderer]
    Client --> Logic[Game Logic / State Manager]
    Logic --> Physics[Physics Engine]
    Logic --> AI[AI Core & Navigation]
    
    AI --> VectorDB[Vector DB Engine (FAISS)]
    AI --> RAG[RAG Retrieval Pipeline]
    AI --> LLM[LLM Command Flow]
    
    Logic --> Net[Networking Architecture]
```

## Vector DB Engine Pipeline

```mermaid
flowchart LR
    subgraph Training
        Data[Telemetry Data] --> Ext[Feature Extractor]
        Ext --> Norm[Normalization]
        Norm --> Embed[Embedding Model]
    end
    
    subgraph Storage
        Embed --> Index[FAISS IndexFlatIP]
        Index --> Disk[(vector_store.json)]
    end
    
    subgraph Search
        Query[Live Bot Context] --> QueryEmbed[Embedding]
        QueryEmbed --> IndexSearch[Similarity Search]
        IndexSearch --> Results[Top-K Behaviors]
    end
```

## RAG Retrieval Pipeline

```mermaid
flowchart TD
    Query[Event / Context] --> DB[Vector Search]
    Query --> Keyword[Keyword Search]
    
    DB --> RRF[Reciprocal Rank Fusion]
    Keyword --> RRF
    
    RRF --> Context[Context Builder]
    Context --> Filter[Budget & Bonferroni Filter]
    Filter --> Prompt[LLM Prompt Injection]
```

## LLM Command Flow

```mermaid
flowchart LR
    State[Game State] --> RAG[RAG Context]
    RAG --> LLM[Local LLM / Llama_cpp]
    LLM --> Parse[Command Parser]
    Parse --> Action[Action Space Execute]
    Action --> State
```

## Networking Architecture

```mermaid
flowchart TD
    subgraph Server
        Host[Dedicated Host / Authority]
        StateMem[State Memory]
    end
    
    subgraph Clients
        C1[Client 1]
        C2[Client 2]
    end
    
    C1 -- UDP Input --> Host
    C2 -- UDP Input --> Host
    
    Host -- UDP State Snapshot --> C1
    Host -- UDP State Snapshot --> C2
```
