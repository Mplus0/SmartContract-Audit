window.experiment = {
  "v1": {
    "dev": 12,
    "test": 8,
    "total": 20
  },
  "v2": {
    "dev": 24,
    "test": 16,
    "total": 40
  },
  "categories": 3,
  "families": 25,
  "records": 64,
  "methodCount": 4,
  "rules": {
    "name": "Rules",
    "counts": [
      9,
      1,
      29,
      3
    ],
    "rates": [
      90.0,
      75.0,
      81.82,
      3.33
    ],
    "time": 19.92085365999995,
    "usd": 0.0,
    "tokens": 0,
    "success": 16,
    "total": 16,
    "successRate": 100.0
  },
  "slither": {
    "name": "Slither",
    "counts": [
      7,
      1,
      29,
      5
    ],
    "rates": [
      87.5,
      58.33,
      70.0,
      3.33
    ],
    "time": 57.37593756900009,
    "usd": 0.0,
    "tokens": 0,
    "success": 16,
    "total": 16,
    "successRate": 100.0
  },
  "llm": {
    "name": "LLM",
    "counts": [
      11,
      2,
      28,
      1
    ],
    "rates": [
      84.62,
      91.67,
      88.0,
      6.67
    ],
    "time": 327.21541183199986,
    "usd": 0.06561876,
    "tokens": 50515,
    "success": 14,
    "total": 16,
    "successRate": 87.5
  },
  "collaborative": {
    "name": "Slither + LLM",
    "counts": [
      11,
      2,
      28,
      1
    ],
    "rates": [
      84.62,
      91.67,
      88.0,
      6.67
    ],
    "time": 257.5571917609999,
    "usd": 0.051575208000000004,
    "tokens": 38601,
    "success": 15,
    "total": 16,
    "successRate": 93.75
  },
  "positive": 12,
  "negative": 30,
  "pairs": 42,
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
      "id": "SCA-018",
      "common": false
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
    }
  ],
  "common": 14,
  "reused": 48,
  "added": 16,
  "alerts": 17,
  "confirmed": 16,
  "dismissed": 1,
  "additions": 5,
  "final": 21,
  "timeSaved": 21.29,
  "costSaved": 21.4,
  "successGain": 6.25,
  "f1Gain": 18.0,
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
