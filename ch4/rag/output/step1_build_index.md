
========================================================================
第 1 步 建库：分块 + 向量索引 + 中文 BM25 索引
========================================================================
运行配置（不含密钥）:
  资料目录      = C:\projet\homework\ch4\rag\data
  embed_backend = local (本地模型，无需 key)
  embed_model   = BAAI/bge-small-zh-v1.5 / 512d
  llm_primary   = deepseek-chat @ https://api.deepseek.com/v1
  llm_fallback  = qwen3-coder-plus @ https://portal.qwen.ai/v1
  chunk         = 384 tokens / overlap 76
  top_k/cand    = 5 / 20
  rrf           = k=60, 权重 vector=1 / bm25=1
  index_keep    = 3（0=保留全部历史版本）

[1/5] 语料扫描
  资料目录 : C:\projet\homework\ch4\rag\data
  扫描规则 : 递归 .md/.ts，排除 node_modules/dist/.git/.venv/__pycache__
  文件数   : 13
  字符总数 : 10,463
    - artifacts/login-flow.md  (184 行, 6633 bytes)
    - README_login_demo.md  (12 行, 421 bytes)
    - src/app.ts  (18 行, 410 bytes)
    - src/db/database.ts  (44 行, 971 bytes)
    - src/middleware/auth-middleware.ts  (27 行, 664 bytes)
    - src/repositories/user-repository.ts  (12 行, 365 bytes)
    - src/routes/login.ts  (27 行, 729 bytes)
    - src/routes/profile.ts  (12 行, 344 bytes)
    - src/server.ts  (9 行, 185 bytes)
    - src/services/auth-service.ts  (38 行, 954 bytes)
    - src/types/user.ts  (18 行, 364 bytes)
    - src/utils/password.ts  (8 行, 255 bytes)
    - src/utils/token.ts  (22 行, 618 bytes)

[2/5] 分块
  chunk_size=384, chunk_overlap=76, 节点数=21
  分块口径=token, 去重丢弃=0 块
  分块样例:
    node_id : artifacts/login-flow.md:176-183:cf3a7e56110f:8
    source  : artifacts/login-flow.md L176-L183 6. 会话有效期
    section : 6. 会话有效期
    hash    : cf3a7e56110f
    text    : 会话有效期

登录成功后，`src/services/auth-service.ts` 会调用 `issueAccessToken` 签发访问令牌。
该访问令牌对应的登录会话有效期为 **15 分钟**。

- 有效期起点：`POST /api/login` 返回 `accessToken` 的时刻。
- 有效期终点：超过 15 分钟后，客户端必须重新登录以获取新的 `accessToken`。


[3/5] Embedding
  backend=local, model=BAAI/bge-small-zh-v1.5, dim=512

[4/5] 双路索引落盘与自检
  index_id  : index-510afe20
  向量索引  : C:\projet\homework\ch4\rag\storage\index-510afe20\vector  (SimpleVectorStore)
  BM25 索引 : C:\projet\homework\ch4\rag\storage\index-510afe20\bm25  (tokenizer=jieba)
  同一批节点: vector=21, bm25=21, 集合一致=True
  BM25 自检 : Top-1 = artifacts/login-flow.md L176-L183 6. 会话有效期
  指针      : C:\projet\homework\ch4\rag\storage\current.json

[5/5] 完成
  语料指纹 : 4b1582f4c3e0841900d7c14e23179ae68740cbef1bb11feffef46ca1f04cc5c1
  证据文件 : C:\projet\homework\ch4\rag\output\step1_build_index.md
