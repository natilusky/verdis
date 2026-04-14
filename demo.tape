Output demo.gif
Output demo.mp4

Require verdis

Set Shell "zsh"
Set FontFamily "JetBrains Mono"
Set FontSize 16
Set Width 1200
Set Height 600
Set Padding 20
Set Theme "Catppuccin Mocha"
Set TypingSpeed 50ms
Set Framerate 30

Set WindowBar Colorful
Set Margin 20
Set MarginFill "#1e1e2e"
Set BorderRadius 10

Hide
Type "cd ~/demo-project && clear"
Enter
Wait+Line /\$/
Show

Type "verdis review ."
Enter
Wait+Screen /Analysis complete/
Sleep 3s

Screenshot analysis-output.png

Type "verdis findings --severity high"
Enter
Sleep 3s

Type "echo 'Thanks for watching!'"
Enter
Sleep 2s
