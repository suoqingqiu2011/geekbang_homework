
========================================================================
第 3 步 --restore：恢复 15 分钟基线并重建双路索引
========================================================================
目标资料 : C:\projet\homework\ch4\rag\data\artifacts\login-flow.md
基线快照 : C:\projet\homework\ch4\rag\storage\.baseline\login-flow.md
  sha256  : 6ce6c6e7551e -> 4e40bc07d31e
  恢复后 §6 含「15 分钟」: True

------------------------------------------------------------------------
[R] 重建双路索引
------------------------------------------------------------------------
  新索引  : index-510afe20  节点数: 21
  向量索引: C:\projet\homework\ch4\rag\storage\index-510afe20\vector
  BM25索引: C:\projet\homework\ch4\rag\storage\index-510afe20\bm25  (tokenizer=jieba)
  语料指纹: 4b1582f4c3e0841900d7c14e23179ae68740cbef1bb11feffef46ca1f04cc5c1
  ✅ R1 资料 §6 恢复为旧值  §6 含「15 分钟」
  ✅ R2 索引 §6 含旧值  §6 含「15 分钟」节点=1
  ✅ R3 索引 §6 无新值  §6 含「20 分钟」节点=0
恢复完成：资料与双路索引均已回到 15 分钟，可重跑 step2 复现截图。
证据文件: C:\projet\homework\ch4\rag\output\step3_restore.md
