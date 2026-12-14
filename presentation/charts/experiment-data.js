window.experiment = {
  "run": "extension-v3-prompt-opt",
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
      11,
      2,
      32,
      3
    ],
    "rates": [
      84.62,
      78.57,
      81.48,
      5.88
    ],
    "time": 4.196450837000157,
    "usd": 0.0,
    "tokens": 0,
    "success": 16,
    "total": 16,
    "successRate": 100.0
  },
  "slither": {
    "name": "Slither",
    "counts": [
      9,
      2,
      32,
      5
    ],
    "rates": [
      81.82,
      64.29,
      72.0,
      5.88
    ],
    "time": 8.832145547002256,
    "usd": 0.0,
    "tokens": 0,
    "success": 16,
    "total": 16,
    "successRate": 100.0
  },
  "llm": {
    "name": "LLM",
    "counts": [
      13,
      6,
      28,
      1
    ],
    "rates": [
      68.42,
      92.86,
      78.79,
      17.65
    ],
    "time": 218.3810296419988,
    "usd": 0.065861424,
    "tokens": 50695,
    "success": 16,
    "total": 16,
    "successRate": 100.0
  },
  "collaborative": {
    "name": "Slither + LLM",
    "counts": [
      14,
      2,
      32,
      0
    ],
    "rates": [
      87.5,
      100.0,
      93.33,
      5.88
    ],
    "time": 334.0222046559993,
    "usd": 0.09390168000000002,
    "tokens": 73649,
    "success": 16,
    "total": 16,
    "successRate": 100.0
  },
  "positive": 14,
  "negative": 34,
  "pairs": 48,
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
      "common": true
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
  "common": 16,
  "alerts": 22,
  "confirmed": 19,
  "dismissed": 3,
  "additions": 10,
  "merged": 1,
  "final": 28,
  "timeChange": 52.95,
  "costChange": 42.57,
  "f1VsSlither": 21.33,
  "f1VsLlm": 14.55,
  "recovered": 5,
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
