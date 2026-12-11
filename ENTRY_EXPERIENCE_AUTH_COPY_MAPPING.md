# Entry Experience Auth Copy Mapping

All mappings are presentation-only. HTTP status, API detail, permission result, and session state remain unchanged.

| Real state | Candidate title | Candidate message / action | Raw detail shown |
|---|---|---|---:|
| Initial unauthenticated restore | 账号登录 | Continue with the real account form; no expiry warning. | No |
| Login 401 | 请检查登录信息 | 账号或密码错误。 | No |
| Login network/5xx/other failure | 暂时无法登录 | 暂时无法登录，请稍后重试。 | No |
| Active session 401 | 登录状态已过期 | 请重新登录后继续。完成登录后将进入默认工作空间。 | No |
| Capability denied | 暂无访问权限 | 当前账号无权访问此内容；return to Assistant. | No |
| Auth restore pending | 正在验证登录状态 | 正在确认当前会话与账号权限，请稍候。 | No |

No copy was added for registration, email verification, forgot password, or reset password because those contracts do not exist.

