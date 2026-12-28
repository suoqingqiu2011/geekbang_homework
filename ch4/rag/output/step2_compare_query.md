
========================================================================
第 2 步 三路检索对比 + 混合检索回答
========================================================================
问题: 登录会话的有效期是多少分钟？
说明: q4-2.md 正文写“前 3 条”、代码块写“前 5 条”，本报告统一展示 Top-5。

索引: index-510afe20  节点数: 21
Embedding: local/BAAI/bge-small-zh-v1.5/512d
BM25 分词: jieba   候选深度: 20   展示条数: 5

------------------------------------------------------------------------
向量检索 Top-5
------------------------------------------------------------------------
  分数语义: 余弦相似度，越大越相关
   1. cos=0.6577  artifacts/login-flow.md L176-L183 6. 会话有效期  [bm25#1, vector#1]
      会话有效期 登录成功后，`src/services/auth-service.ts` 会调用 `issueAccessToken` 签发访问令牌。 该访问令牌对应的登录会话有效期为 **15 分钟**。 - 有效期起点：`POST /api
   2. cos=0.3868  src/app.ts L1-L17 (文件头部)  [bm25#15, vector#2]
      import express from "express"; import { loginRouter } from "./routes/login"; import { profileRouter } from "./routes/pro
   3. cos=0.3817  artifacts/login-flow.md L150-L176 4. 登录后的鉴权调用链  [bm25#3, vector#3]
      中间件把该信息写入 `response.locals.currentUser` 7. `profileRouter` 处理函数返回当前用户信息 可简化为： `GET /api/profile -> authMiddleware -> par
   4. cos=0.3710  artifacts/login-flow.md L25-L52 2.2 Service 层  [vector#4]
      ### 2.2 Service 层 `src/services/auth-service.ts` - 调用 `userRepository.findByEmail(email)` 查询用户。 - 用户不存在时抛出 `User not fou
   5. cos=0.3697  artifacts/login-flow.md L1-L31 login_demo 登录调用链说明  [bm25#2, vector#5]
      # login_demo 登录调用链说明 ## 1. 登录入口 - 服务启动入口：`src/server.ts` - `createApp()` 创建 Express 应用。 - `app.listen(3001)` 启动 HTTP 服务。

------------------------------------------------------------------------
BM25 检索 Top-5
------------------------------------------------------------------------
  分数语义: BM25 得分，越大越相关
   1. bm25=6.3826  artifacts/login-flow.md L176-L183 6. 会话有效期  [bm25#1, vector#1]
      会话有效期 登录成功后，`src/services/auth-service.ts` 会调用 `issueAccessToken` 签发访问令牌。 该访问令牌对应的登录会话有效期为 **15 分钟**。 - 有效期起点：`POST /api
   2. bm25=0.6438  artifacts/login-flow.md L1-L31 login_demo 登录调用链说明  [bm25#2, vector#5]
      # login_demo 登录调用链说明 ## 1. 登录入口 - 服务启动入口：`src/server.ts` - `createApp()` 创建 Express 应用。 - `app.listen(3001)` 启动 HTTP 服务。
   3. bm25=0.6191  artifacts/login-flow.md L150-L176 4. 登录后的鉴权调用链  [bm25#3, vector#3]
      中间件把该信息写入 `response.locals.currentUser` 7. `profileRouter` 处理函数返回当前用户信息 可简化为： `GET /api/profile -> authMiddleware -> par
   4. bm25=0.6166  artifacts/login-flow.md L138-L157 4. 登录后的鉴权调用链  [bm25#4, vector#7]
      登录后的鉴权调用链 登录接口返回的 `accessToken` 会被后续受保护接口使用，例如 `GET /api/profile`。 调用链如下： 1. 客户端把登录得到的 token 放入请求头： - `Authorization: Be
   5. bm25=0.5098  README_login_demo.md L1-L11 Login Demo  [bm25#5, vector#19]
      # Login Demo ## 关键文件 - `src/routes/login.ts`: 登录入口，`POST /api/login` - `src/services/auth-service.ts`: 登录业务逻辑 - `src/rep

------------------------------------------------------------------------
RRF 混合检索 Top-5
------------------------------------------------------------------------
  分数语义: 加权 RRF=Σ w/(60+rank)，w=向量 1 / BM25 1；默认 1/1 等价标准 RRF，零分候选先过滤；仅用于排序，不可与余弦/BM25 直接比较
   1. rrf=0.0333  artifacts/login-flow.md L176-L183 6. 会话有效期  [bm25#1, vector#1]
      会话有效期 登录成功后，`src/services/auth-service.ts` 会调用 `issueAccessToken` 签发访问令牌。 该访问令牌对应的登录会话有效期为 **15 分钟**。 - 有效期起点：`POST /api
   2. rrf=0.0323  artifacts/login-flow.md L150-L176 4. 登录后的鉴权调用链  [bm25#3, vector#3]
      中间件把该信息写入 `response.locals.currentUser` 7. `profileRouter` 处理函数返回当前用户信息 可简化为： `GET /api/profile -> authMiddleware -> par
   3. rrf=0.0320  artifacts/login-flow.md L1-L31 login_demo 登录调用链说明  [bm25#2, vector#5]
      # login_demo 登录调用链说明 ## 1. 登录入口 - 服务启动入口：`src/server.ts` - `createApp()` 创建 Express 应用。 - `app.listen(3001)` 启动 HTTP 服务。
   4. rrf=0.0310  artifacts/login-flow.md L138-L157 4. 登录后的鉴权调用链  [bm25#4, vector#7]
      登录后的鉴权调用链 登录接口返回的 `accessToken` 会被后续受保护接口使用，例如 `GET /api/profile`。 调用链如下： 1. 客户端把登录得到的 token 放入请求头： - `Authorization: Be
   5. rrf=0.0299  artifacts/login-flow.md L69-L99 2.6 Token 工具  [bm25#6, vector#10]
      ` - 再解码并解析出用户身份载荷 ### 2.7 认证中间件 `src/middleware/auth-middleware.ts` - 该中间件不参与“登录”本身，而是用于“登录后访问受保护接口”。 - 它从 `Authorizatio

混合命中构成:
  双路命中=5  仅向量=0  仅BM25=0
  自检: 唯一节点=5/5  双路命中=5

------------------------------------------------------------------------
混合检索证据
------------------------------------------------------------------------
  [1] artifacts/login-flow.md L176-L183 6. 会话有效期
  [2] artifacts/login-flow.md L150-L176 4. 登录后的鉴权调用链
  [3] artifacts/login-flow.md L1-L31 login_demo 登录调用链说明
  [4] artifacts/login-flow.md L138-L157 4. 登录后的鉴权调用链
  [5] artifacts/login-flow.md L69-L99 2.6 Token 工具

------------------------------------------------------------------------
混合检索回答（模型: deepseek-chat）
------------------------------------------------------------------------
登录会话的有效期为 15 分钟 [1]。

------------------------------------------------------------------------
引用校验
------------------------------------------------------------------------
  [1] artifacts/login-flow.md L176-L183 6. 会话有效期
  结论: 通过

证据文件: C:\projet\homework\ch4\rag\output\step2_compare_query.md
