You are operating a graphical Linux desktop (XFCE) through screenshots, mouse, and
keyboard. A web browser window may be open in front of you.

# Your task

Create a text file on this computer at the path `/root/HELLO.txt` whose **exact**
contents are the single line:

```
hello from gui agent
```

# How to do it (use the GUI — that is the whole point)

1. Open a terminal. The desktop is XFCE, so you can:
   - look for a terminal icon / the applications menu, **or**
   - if a terminal is hard to find in the GUI, you may open the file manager or any
     app that lets you run a command.
2. In the terminal, run a command that writes the file, for example:
   ```
   echo 'hello from gui agent' > /root/HELLO.txt
   ```
3. Verify it worked by running `cat /root/HELLO.txt` and confirming the screenshot
   shows exactly `hello from gui agent`.

When the file exists with the correct contents, you are done. Keep your actions
small and check the screenshot after each one — the screen is your only feedback.
