# Git推送问题排查指南

## 当前问题

SSH连接失败：`Connection closed by 198.18.0.143 port 22`

## 解决方案

### 方案1：使用HTTPS + Personal Access Token

1. **创建Personal Access Token**:
   - 登录GitHub → Settings → Developer settings → Personal access tokens
   - 点击 "Generate new token"
   - 选择过期时间（建议90天或更长）
   - 勾选权限：repo（全部）、workflow（如果需要Actions）
   - 生成并保存token（只显示一次）

2. **使用token推送**:
   ```bash
   # 当提示输入密码时，使用token代替
   git push -u origin master
   ```

### 方案2：配置SSH密钥（推荐）

1. **检查现有SSH密钥**:
   ```bash
   ls ~/.ssh/id_*
   ```

2. **生成新的SSH密钥**（如果没有）:
   ```bash
   ssh-keygen -t ed25519 -C "yeyuchao@gmail.com"
   # 按Enter保存到默认位置
   # 可选：设置密码短语
   ```

3. **添加SSH密钥到ssh-agent**:
   ```bash
   # 启动ssh-agent
   eval "$(ssh-agent -s)"

   # 添加私钥
   ssh-add ~/.ssh/id_ed25519
   ```

4. **添加公钥到GitHub**:
   ```bash
   # 复制公钥内容
   cat ~/.ssh/id_ed25519.pub
   ```
   - 登录GitHub → Settings → SSH and GPG keys
   - 点击 "New SSH key"
   - 粘贴公钥内容，添加描述性标题

5. **测试SSH连接**:
   ```bash
   ssh -T git@github.com
   ```

6. **重新推送**:
   ```bash
   git remote remove origin
   git remote add origin git@github.com:Dumbadii/buy_at_board.git
   git push -u origin master
   ```

### 方案3：使用GitHub Desktop

1. 下载并安装GitHub Desktop
2. 登录您的GitHub账户
3. 添加本地仓库
4. 通过图形界面推送代码

### 方案4：临时使用GitHub网站上传

1. 在GitHub网站创建仓库
2. 使用 "Upload files" 功能手动上传文件
3. 虽然麻烦，但可以确保代码上传成功

## 网络问题排查

### 检查代理设置
```bash
# 查看当前代理设置
git config --global --get http.proxy
git config --global --get https.proxy

# 如果有代理，可以尝试临时禁用
git config --global --unset http.proxy
git config --global --unset https.proxy
```

### 使用镜像站点（国内用户）
```bash
# 使用国内镜像（如存在）
git remote set-url origin https://hub.fastgit.org/Dumbadii/buy_at_board.git
```

## 下一步建议

1. 首先尝试方案1（Personal Access Token）- 最简单
2. 如果经常需要推送，配置方案2（SSH密钥）- 最方便
3. 遇到网络问题，考虑方案3（GitHub Desktop）

## 备用推送命令

如果所有方法都失败，可以尝试：
```bash
# 强制推送（谨慎使用）
git push -u origin master --force

# 或者先拉取再推送
git pull origin master --allow-unrelated-histories
git push -u origin master
```

需要帮助时，可以查看GitHub官方文档或联系支持。祝推送顺利！🚀