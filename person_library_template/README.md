# 人物库填写说明

你只需要做两件事：
1. 在 `persons/person_xxx/images/` 里放该人物代表图（建议 3~10 张）
2. 在 `person_manifest.csv` 或 `person_manifest.json` 中填写人物名

## 目录结构
```text
person_library_template/
  person_manifest.csv
  person_manifest.json
  persons/
    person_001/
      images/
    person_002/
      images/
    ...
```

## 图片建议
- 每个人物至少 3 张，建议 5~10 张
- 尽量覆盖：正脸、侧脸、不同光照、不同服装
- 单张图片建议清晰可见头肩区域

## 命名建议
- `person_name` 用真实角色名，例如：`林晚晴`
- `alias` 可写别名或演员名，例如：`晚晴|女主|演员A`

## 你填完后
告诉我人物库路径，我会直接接入识别流程（跳过自动聚类建库，直接按你的人物库匹配）。
