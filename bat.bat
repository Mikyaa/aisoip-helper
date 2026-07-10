# удалить историю Git
rmdir /s /q .git

# создать заново
git init

git branch -M main
git remote add origin https://github.com/Mikyaa/aisoip-helper.git

git add .
git commit -m "Initial commit"

git push -u origin main
