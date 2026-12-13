window.experiment = {
  "v1": {
    "dev": 12,
    "test": 8,
    "total": 20
  },
  "v3": {
    "dev": 24,
    "test": 16,
    "total": 40
  },
  "categories": 3,
  "families": 26,
  "records": 64,
  "methodCount": 4,
  "rules": {
    "name": "Rules",
    "counts": [
      10,
      1,
      31,
      3
    ],
    "rates": [
      90.91,
      76.92,
      83.33,
      3.12
    ],
    "time": 18.9570292559998,
    "usd": 0.0,
    "tokens": 0,
    "success": 16,
    "total": 16,
    "successRate": 100.0
  },
  "slither": {
    "name": "Slither",
    "counts": [
      8,
      1,
      31,
      5
    ],
    "rates": [
      88.89,
      61.54,
      72.73,
      3.12
    ],
    "time": 54.39662724600021,
    "usd": 0.0,
    "tokens": 0,
    "success": 16,
    "total": 16,
    "successRate": 100.0
  },
  "llm": {
    "name": "LLM",
    "counts": [
      12,
      2,
      30,
      1
    ],
    "rates": [
      85.71,
      92.31,
      88.89,
      6.25
    ],
    "time": 291.2428226150001,
    "usd": 0.056690256,
    "tokens": 42993,
    "success": 15,
    "total": 16,
    "successRate": 93.75
  },
  "collaborative": {
    "name": "Slither + LLM",
    "counts": [
      12,
      2,
      30,
      1
    ],
    "rates": [
      85.71,
      92.31,
      88.89,
      6.25
    ],
    "time": 246.28740667700004,
    "usd": 0.04945224,
    "tokens": 36847,
    "success": 15,
    "total": 16,
    "successRate": 93.75
  },
  "positive": 13,
  "negative": 32,
  "pairs": 45,
  "samples": [
    {
      "id": "SCA-001",
      "common": true
    },
    {
      "id": "SCA-002",
      "common": true
    },
    {
      "id": "SCA-006",
      "common": true
    },
    {
      "id": "SCA-007",
      "common": true
    },
    {
      "id": "SCA-008",
      "common": true
    },
    {
      "id": "SCA-014",
      "common": true
    },
    {
      "id": "SCA-016",
      "common": true
    },
    {
      "id": "SCA-033",
      "common": true
    },
    {
      "id": "SCA-034",
      "common": true
    },
    {
      "id": "SCA-035",
      "common": false
    },
    {
      "id": "SCA-036",
      "common": true
    },
    {
      "id": "SCA-037",
      "common": true
    },
    {
      "id": "SCA-038",
      "common": true
    },
    {
      "id": "SCA-039",
      "common": true
    },
    {
      "id": "SCA-040",
      "common": true
    },
    {
      "id": "SCA-042",
      "common": true
    }
  ],
  "common": 15,
  "reused": 60,
  "added": 4,
  "alerts": 15,
  "confirmed": 14,
  "dismissed": 1,
  "additions": 5,
  "final": 19,
  "timeSaved": 15.44,
  "costSaved": 12.77,
  "f1Gain": 16.16,
  "recovered": 4,
  "repairs": [
    {
      "name": "重入",
      "category": "reentrancy",
      "compiled": true,
      "before": 1,
      "after": 0,
      "safe": "1/1",
      "functional": "2/2"
    },
    {
      "name": "访问控制",
      "category": "access_control",
      "compiled": true,
      "before": 1,
      "after": 0,
      "safe": "1/1",
      "functional": "2/2"
    },
    {
      "name": "未检查外部调用",
      "category": "unchecked_external_call",
      "compiled": true,
      "before": 1,
      "after": 0,
      "safe": "1/1",
      "functional": "2/2"
    }
  ],
  "compile": "3/3",
  "security": "3/3",
  "functional": "6/6",
  "tests": "9/9"
};
