# 事前承認会マルチエージェントシステム (Azure Durable Functions)

Azure Durable Functions と Microsoft Agent Framework を使用した、事前承認会シミュレーションシステムです。複数のAIエージェントが役員会を模擬し、プロジェクト提案を多角的に評価します。

## アーキテクチャ

```
┌─────────────────────────────────────────────────────────────────┐
│                    pre_approval_orchestrator                     │
│                     (メインオーケストレーター)                      │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                  group_chat_orchestrator                         │
│              (サブオーケストレーター・チェックポイント対応)           │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  Coordinator ──▶ CTO / CFO / BusinessHead / Proposer    │    │
│  │    (議長)         (各ターンでチェックポイント保存)          │    │
│  └─────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│              SummarizeConversationActivity                       │
│                    (会話要約生成)                                 │
└─────────────────────────────────────────────────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
┌───────────────────────────┐   ┌───────────────────────────┐
│ SaveConversationFlowActivity│   │   GenerateSlideActivity   │
│   (Mermaid図保存)          │   │  (Vertex AI Gemini画像)   │
└───────────────────────────┘   └───────────────────────────┘
            (並列実行)
```

### 主な特徴

- **Durable Task Extension**: Microsoft Agent Framework のDurable拡張により、各エージェント呼び出しがチェックポイント化され、障害時に途中から再開可能
- **マルチエージェント会話**: 議長が発言者を選択し、議論を進行
- **サーバーレス実行**: Azure Functions による自動スケーリング
- **状態管理**: Durable Task Scheduler によるオーケストレーション状態の永続化

## エージェント構成

| エージェント | 役割 | 発言スタイル |
|------------|------|------------|
| **Coordinator (議長)** | 発言者選択・終了判断 | JSON形式で次の発言者を指定 |
| **CTO** | 技術的観点からの評価 | 「技術的観点から言うと...」 |
| **CFO** | 財務的観点からの評価 | 「財務的観点から言うと...」 |
| **BusinessHead (事業部長)** | 事業戦略的観点からの評価 | 「事業的観点から言うと...」 |
| **Proposer (担当者)** | プロジェクト提案・質問対応 | 提案説明と質問への回答 |

## 前提条件

- Python 3.12+
- [Azure Functions Core Tools v4](https://learn.microsoft.com/azure/azure-functions/functions-run-local)
- Azure OpenAI リソース
- (オプション) Google Cloud プロジェクト (Vertex AI Gemini でスライド生成)
- Docker (ローカル開発用エミュレーター)

## インストール

```bash
cd pre-approval-meeting-functions
pip install -r requirements.txt
```

### 依存パッケージ

```
azure-functions
azure-functions-durable>=1.2.4
agent-framework
agent-framework-azurefunctions
azure-identity
google-genai
pydantic>=2.0
```

## 環境変数設定

`local.settings.json` を編集するか、環境変数を設定してください。

```json
{
  "Values": {
    "AzureWebJobsStorage": "<Azure Storage接続文字列 または Azurite>",
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "AZURE_OPENAI_ENDPOINT": "https://<your-resource>.openai.azure.com/",
    "AZURE_OPENAI_CHAT_DEPLOYMENT_NAME": "gpt-4o-mini",
    "GOOGLE_CLOUD_PROJECT": "<your-gcp-project>",
    "GOOGLE_CLOUD_LOCATION": "global",
    "VERTEX_AI_MODEL": "gemini-2.0-flash-preview-image-generation",
    "DURABLE_TASK_SCHEDULER_CONNECTION_STRING": "Endpoint=http://localhost:8080;Authentication=None",
    "TASKHUB_NAME": "default"
  }
}
```

### 環境変数の説明

| 変数名 | 必須 | 説明 |
|-------|------|------|
| `AZURE_OPENAI_ENDPOINT` | Yes | Azure OpenAI エンドポイント URL |
| `AZURE_OPENAI_CHAT_DEPLOYMENT_NAME` | Yes | デプロイメント名 (例: gpt-4o-mini) |
| `GOOGLE_CLOUD_PROJECT` | No | GCPプロジェクトID (スライド生成用) |
| `VERTEX_AI_MODEL` | No | Vertex AI モデル名 |
| `DURABLE_TASK_SCHEDULER_CONNECTION_STRING` | Yes | Durable Task Scheduler 接続文字列 |
| `TASKHUB_NAME` | Yes | タスクハブ名 |

## ローカル開発

### 1. エミュレーター起動

```bash
# Durable Task Scheduler エミュレーター起動
docker run -d -p 8080:8080 -p 8082:8082 mcr.microsoft.com/dts/dts-emulator:latest
```

- gRPC Endpoint: `http://localhost:8080`
- Dashboard: `http://localhost:8082`

### 2. Azure Functions 起動

```bash
func start
```

## API エンドポイント

### オーケストレーション開始

```http
POST /api/pre-approval/start
Content-Type: application/json

{
    "proposal": "新しいAIチャットボットシステムの導入を提案します..."
}
```

**レスポンス例:**
```json
{
    "id": "<instance-id>",
    "statusQueryGetUri": "http://localhost:7071/...",
    "sendEventPostUri": "http://localhost:7071/...",
    "terminatePostUri": "http://localhost:7071/...",
    "purgeHistoryDeleteUri": "http://localhost:7071/..."
}
```

### ステータス確認

```http
GET /api/pre-approval/status/{instanceId}
```

**レスポンス例 (完了時):**
```json
{
    "instance_id": "<instance-id>",
    "runtime_status": "Completed",
    "output": {
        "messages": [...],
        "summary": "会議の要約...",
        "flow_path": "output/conversation_flow_20241214_123456.md",
        "slide_path": "output/slide_20241214_123456.png"
    }
}
```

### ヘルスチェック

```http
GET /api/health
```

## プロジェクト構造

```
pre-approval-meeting-functions/
├── function_app.py              # メインエントリポイント・オーケストレーター
├── host.json                    # Azure Functions ホスト設定
├── local.settings.json          # ローカル環境変数
├── requirements.txt             # Python依存パッケージ
├── test-api.http                # APIテスト用HTTPファイル
├── activities/
│   ├── __init__.py
│   ├── group_chat_activity.py
│   ├── save_flow_activity.py   # Mermaid図保存
│   ├── slide_gen_activity.py   # Vertex AI スライド生成
│   └── summarize_activity.py   # 会話要約
├── orchestrators/
│   ├── __init__.py
│   └── group_chat_orchestrator.py  # サブオーケストレーター
├── pre_approval_agents/
│   ├── __init__.py
│   ├── executives.py           # 役員エージェント
│   ├── prompts.py              # システムプロンプト定義
│   └── proposer.py             # 担当者エージェント
├── shared/
│   ├── __init__.py
│   └── models.py               # データモデル
├── utils/
│   ├── __init__.py
│   ├── slide_generator.py
│   └── summarizer.py
└── workflows/
    ├── __init__.py
    ├── group_chat.py
    └── visualization.py
```

## 出力ファイル

オーケストレーション完了後、以下のファイルが `output/` ディレクトリに生成されます:

| ファイル | 説明 |
|---------|------|
| `conversation_flow_YYYYMMDD_HHMMSS.md` | 会話フローのMermaid図 |
| `slide_YYYYMMDD_HHMMSS.png` | スライド画像 (Vertex AI Gemini) |
| `slide_YYYYMMDD_HHMMSS.md` | フォールバック時のMarkdownスライド |

## 終了条件

議長エージェント (Coordinator) は以下の条件で議論を終了します:

1. 全ての役員 (CTO, CFO, 事業部長) が少なくとも1回発言した
2. 主要な懸念点について議論が尽くされた
3. 結論または次のアクションが明確になった

最大ターン数: **20回**

## 参考リンク

- [Microsoft Agent Framework - Durable Agents](https://learn.microsoft.com/agent-framework/user-guide/agents/agent-types/durable-agent/create-durable-agent)
- [Azure Durable Functions](https://learn.microsoft.com/azure/azure-functions/durable/durable-functions-overview)
- [Durable Task Scheduler](https://learn.microsoft.com/azure/azure-functions/durable/durable-task-scheduler/durable-task-scheduler)
- [Azure OpenAI Service](https://learn.microsoft.com/azure/ai-services/openai/)
- [Vertex AI Gemini](https://cloud.google.com/vertex-ai/generative-ai/docs/image/generate-images)
