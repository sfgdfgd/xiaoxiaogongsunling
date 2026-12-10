from __future__ import annotations

import ctypes
import math
import random
import sys
import textwrap
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from PIL import Image, ImageTk

APP_NAME = '小小公孙灵'
CHROMA = '#ff00ff'
SOURCE_SIZE = 1254
SCENE_W, SCENE_H = 1350, 1400
CHAR_X, CHAR_Y = 48, 140
DEFAULT_SCALE = 0.42
MIN_SCALE, MAX_SCALE = 0.26, 0.68
KEY_BINDINGS = [(ord(k),k) for k in 'QWERASDFZXCV'] + [(0x09,'TAB'),(0x10,'SHIFT'),(0x11,'CTRL')]
SUPPORTED_KEYS = tuple(label for _,label in KEY_BINDINGS)


def resource_path(name: str) -> Path:
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    asset_root = root / 'assets'
    if not asset_root.exists(): asset_root = root / 'runtime-assets'
    return asset_root / name


def dpi_awareness() -> None:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception: pass


class POINT(ctypes.Structure):
    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]


def cursor_position() -> tuple[int, int]:
    p = POINT(); ctypes.windll.user32.GetCursorPos(ctypes.byref(p)); return int(p.x), int(p.y)


def key_down(vk: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


class DesktopPet:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.overrideredirect(True)
        self.root.configure(bg=CHROMA)
        self.root.attributes('-topmost', True)
        try: self.root.wm_attributes('-transparentcolor', CHROMA)
        except tk.TclError: pass
        self.canvas = tk.Canvas(self.root, bg=CHROMA, bd=0, highlightthickness=0, cursor='hand2')
        self.canvas.pack(fill='both', expand=True)
        self.scale = DEFAULT_SCALE
        self.topmost = tk.BooleanVar(value=True)

        self.masters = {
            'base': Image.open(resource_path('base.png')).convert('RGBA'),
            'right': Image.open(resource_path('right-3-3.png')).convert('RGBA'),
            'idle': Image.open(resource_path('left-idle.png')).convert('RGBA'),
        }
        for key in SUPPORTED_KEYS:
            self.masters[f'press-{key}'] = Image.open(resource_path(f'left-press-{key}.png')).convert('RGBA')
            self.masters[f'highlight-{key}'] = Image.open(resource_path(f'highlight-{key}.png')).convert('RGBA')

        self.current_left = 'idle'
        self.current_highlight: str | None = None
        self.active_key: str | None = None
        self.key_states = {vk: False for vk,_ in KEY_BINDINGS}
        self.key_order: list[str] = []
        self.arm_token = 0
        self.photos: dict[str, ImageTk.PhotoImage] = {}
        self.items: dict[str, int] = {}
        self.render_sx = self.render_sy = 1.0

        self.screen_w, self.screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.anchor_x = float(self.screen_w - int(SCENE_W*self.scale) - 35)
        self.anchor_y = float(self.screen_h - int(SCENE_H*self.scale) - 55)
        self.right_fx = self.right_fy = 0.0
        self.right_frame = (3,3)
        self.pet_dx = self.pet_dy = 0.0
        self.dragging = self.drag_moved = False
        self.press_mouse = (0,0); self.press_window = (0.0,0.0)

        self.interaction: str | None = None
        self.interaction_index = 0
        self.interaction_started = 0.0
        self.interaction_duration = 0.7
        self.bubble_text = ''
        self.bubble_until = 0.0
        self.dialogues = ['这次只用原图，不乱改颜色。','右手正在跟着鼠标走。','键帽和手指对上啦。','轻一点，键盘会害羞。','绿色眼睛一直都在。','别催，我正在认真按键。']

        self.menu = tk.Menu(self.root, tearoff=False, font=('Microsoft YaHei UI',10))
        sizes = tk.Menu(self.menu, tearoff=False, font=('Microsoft YaHei UI',10))
        sizes.add_command(label='小（70%）', command=lambda:self.set_scale(DEFAULT_SCALE*0.70))
        sizes.add_command(label='标准（100%）', command=lambda:self.set_scale(DEFAULT_SCALE))
        sizes.add_command(label='大（130%）', command=lambda:self.set_scale(DEFAULT_SCALE*1.30))
        sizes.add_command(label='特大（155%）', command=lambda:self.set_scale(DEFAULT_SCALE*1.55))
        self.menu.add_cascade(label='调整大小', menu=sizes)
        self.menu.add_checkbutton(label='始终置顶', variable=self.topmost, command=self.toggle_topmost)
        self.menu.add_separator(); self.menu.add_command(label='退出桌宠', command=self.close)

        self.canvas.bind('<ButtonPress-1>', self.on_press)
        self.canvas.bind('<B1-Motion>', self.on_drag)
        self.canvas.bind('<ButtonRelease-1>', self.on_release)
        self.canvas.bind('<Button-3>', self.show_menu)
        self.canvas.bind('<MouseWheel>', self.on_wheel)
        self.root.protocol('WM_DELETE_WINDOW', self.close)

        self._resize_window(False)
        self._render_all()
        self.root.after(16, self.tick)

    @staticmethod
    def _pos(x: float, y: float) -> str:
        return f'{int(x):+d}{int(y):+d}'

    def _photo(self, master_name: str, sx: float=1.0, sy: float=1.0) -> ImageTk.PhotoImage:
        image = self.masters[master_name]
        size = (max(1,int(SOURCE_SIZE*self.scale*sx)), max(1,int(SOURCE_SIZE*self.scale*sy)))
        resized = image.resize(size, Image.Resampling.LANCZOS)
        # Tk uses a color-keyed window. Binary silhouette alpha prevents semi-transparent
        # edge pixels from blending with the magenta key and creating a purple fringe.
        if not master_name.startswith('highlight-'):
            resized.putalpha(resized.getchannel('A').point(lambda p: 255 if p >= 72 else 0))
        return ImageTk.PhotoImage(resized)

    def _render_all(self, sx: float=1.0, sy: float=1.0) -> None:
        self.render_sx, self.render_sy = sx, sy
        layer_names = {'base':'base','right':'right','left':self.current_left}
        if self.current_highlight: layer_names['highlight'] = self.current_highlight
        for slot, master_name in layer_names.items():
            self.photos[slot] = self._photo(master_name,sx,sy)
            if slot not in self.items:
                self.items[slot] = self.canvas.create_image(0,0,image=self.photos[slot],anchor='nw')
            else:
                self.canvas.itemconfigure(self.items[slot],image=self.photos[slot],state='normal')
        if not self.current_highlight and 'highlight' in self.items:
            self.canvas.itemconfigure(self.items['highlight'],state='hidden')
        self._raise_layers()
        self._position_layers()
        self._draw_bubble()

    def _raise_layers(self) -> None:
        for slot in ('base','highlight','right','left'):
            if slot in self.items: self.canvas.tag_raise(self.items[slot])
        self.canvas.tag_raise('bubble')

    def _position_layers(self) -> None:
        x = CHAR_X*self.scale + self.pet_dx
        y = CHAR_Y*self.scale + self.pet_dy
        for slot in ('base','highlight','left'):
            if slot in self.items: self.canvas.coords(self.items[slot],x,y)
        if 'right' in self.items:
            self.canvas.coords(self.items['right'], x, y)

    def _update_dynamic_layers(self) -> None:
        self.photos['left'] = self._photo(self.current_left,self.render_sx,self.render_sy)
        self.canvas.itemconfigure(self.items['left'],image=self.photos['left'])
        if self.current_highlight:
            self.photos['highlight'] = self._photo(self.current_highlight,self.render_sx,self.render_sy)
            if 'highlight' not in self.items:
                self.items['highlight'] = self.canvas.create_image(0,0,image=self.photos['highlight'],anchor='nw')
            else:
                self.canvas.itemconfigure(self.items['highlight'],image=self.photos['highlight'],state='normal')
        elif 'highlight' in self.items:
            self.canvas.itemconfigure(self.items['highlight'],state='hidden')
        self._raise_layers(); self._position_layers()

    def _resize_window(self, keep_center: bool=True) -> None:
        old_w,old_h=max(1,self.root.winfo_width()),max(1,self.root.winfo_height())
        new_w,new_h=int(SCENE_W*self.scale),int(SCENE_H*self.scale)
        if keep_center:
            self.anchor_x+=(old_w-new_w)/2; self.anchor_y+=(old_h-new_h)/2
        self.root.geometry(f'{new_w}x{new_h}{self._pos(self.anchor_x,self.anchor_y)}')
        self.canvas.configure(width=new_w,height=new_h)

    def set_scale(self,value: float) -> None:
        value=max(MIN_SCALE,min(MAX_SCALE,value))
        if abs(value-self.scale)>0.001:
            self.scale=value; self._resize_window(True); self._render_all()

    def on_wheel(self,event: tk.Event) -> None:
        self.set_scale(self.scale+(0.032 if event.delta>0 else -0.032))

    def toggle_topmost(self) -> None:
        self.root.attributes('-topmost',bool(self.topmost.get()))

    def show_menu(self,event: tk.Event) -> None:
        try: self.menu.tk_popup(event.x_root,event.y_root)
        finally: self.menu.grab_release()

    def on_press(self,event: tk.Event) -> None:
        self.dragging,self.drag_moved=True,False
        self.press_mouse=(event.x_root,event.y_root); self.press_window=(self.anchor_x,self.anchor_y)
        self.canvas.configure(cursor='fleur')

    def on_drag(self,event: tk.Event) -> None:
        dx,dy=event.x_root-self.press_mouse[0],event.y_root-self.press_mouse[1]
        if abs(dx)+abs(dy)>4: self.drag_moved=True
        self.anchor_x,self.anchor_y=self.press_window[0]+dx,self.press_window[1]+dy
        self.root.geometry(self._pos(self.anchor_x,self.anchor_y))

    def on_release(self,_event: tk.Event) -> None:
        click=self.dragging and not self.drag_moved
        self.dragging=False; self.canvas.configure(cursor='hand2')
        if click: self.start_interaction()

    def start_interaction(self) -> None:
        self.interaction=('jump','squash','shake')[self.interaction_index%3]
        self.interaction_index+=1; self.interaction_started=time.monotonic()
        self.interaction_duration={'jump':0.70,'squash':0.72,'shake':0.62}[self.interaction]
        self.bubble_text=random.choice(self.dialogues); self.bubble_until=time.monotonic()+2.5
        self._draw_bubble()

    def _transition_left(self, pressed: bool) -> None:
        # Keep only the two requested endpoint poses: raised idle and key contact.
        # The old middle pose briefly touched the keyboard's blank/space area.
        self.arm_token+=1
        self.current_left=f'press-{self.active_key}' if pressed and self.active_key else 'idle'
        self._update_dynamic_layers()

    def poll_keyboard(self) -> None:
        changed=False
        for vk,key in KEY_BINDINGS:
            down=key_down(vk)
            if down!=self.key_states[vk]:
                self.key_states[vk]=down; changed=True
                if down: self.key_order=[k for k in self.key_order if k!=key]+[key]
                else: self.key_order=[k for k in self.key_order if k!=key]
        if changed:
            new=self.key_order[-1] if self.key_order else None
            if new!=self.active_key:
                self.active_key=new
                self.current_highlight=f'highlight-{new}' if new else None
                self._transition_left(bool(new))
                self._update_dynamic_layers()

    def update_right_follow(self) -> None:
        mx,my=cursor_position()
        # The pet faces the user, so its physical hand/mouse movement is the
        # mirror-opposite of the user's screen-space cursor on both axes.
        nx=-max(-1,min(1,(mx-self.screen_w/2)/max(1,self.screen_w/2)))
        ny=-max(-1,min(1,(my-self.screen_h/2)/max(1,self.screen_h/2)))
        # Ease through the restored v6 7x7 pose grid. Only the original right arm and
        # mouse rotate around the fixed shoulder; the keyboard and mouse pad stay still.
        self.right_fx+=(nx*3-self.right_fx)*0.17
        self.right_fy+=(ny*3-self.right_fy)*0.17
        frame=(max(0,min(6,round(self.right_fx)+3)),max(0,min(6,round(self.right_fy)+3)))
        if frame!=self.right_frame:
            self.right_frame=frame
            self.masters['right']=Image.open(resource_path(f'right-{frame[0]}-{frame[1]}.png')).convert('RGBA')
            self.photos['right']=self._photo('right',self.render_sx,self.render_sy)
            self.canvas.itemconfigure(self.items['right'],image=self.photos['right'])

    def update_interaction(self) -> None:
        if not self.interaction:
            self.pet_dx=self.pet_dy=0; self._position_layers(); return
        t=min(1,(time.monotonic()-self.interaction_started)/self.interaction_duration)
        if self.interaction=='jump':
            self.pet_dy=-86*self.scale*math.sin(math.pi*t)
        elif self.interaction=='shake':
            self.pet_dx=23*self.scale*math.sin(10*math.pi*t)*(1-t)
        else:
            pulse=math.sin(math.pi*t); sx=1+0.11*pulse; sy=1-0.17*pulse
            self._render_all(sx,sy); self.pet_dy=(1-sy)*SOURCE_SIZE*self.scale*0.34
        self._position_layers()
        if t>=1:
            self.interaction=None; self.pet_dx=self.pet_dy=0; self._render_all()

    def _draw_bubble(self) -> None:
        self.canvas.delete('bubble')
        if not self.bubble_text or time.monotonic()>=self.bubble_until: return
        s=self.scale; x1,y1,x2,y2=20*s,24*s,610*s,132*s
        self.canvas.create_polygon(385*s,130*s,445*s,130*s,420*s,176*s,fill='#fffdfa',outline='#626775',width=max(1,int(3*s)),tags='bubble')
        pts=(x1,y1+22*s,x1+22*s,y1,x2-22*s,y1,x2,y1+22*s,x2,y2-22*s,x2-22*s,y2,x1+22*s,y2,x1,y2-22*s)
        self.canvas.create_polygon(*pts,smooth=True,splinesteps=20,fill='#fffdfa',outline='#626775',width=max(1,int(3*s)),tags='bubble')
        txt='\n'.join(textwrap.wrap(self.bubble_text,16))
        self.canvas.create_text((x1+x2)/2,(y1+y2)/2,text=txt,fill='#2f3340',font=('Microsoft YaHei UI',max(9,int(24*s)),'bold'),justify='center',tags='bubble')
        self.canvas.tag_raise('bubble')

    def tick(self) -> None:
        self.poll_keyboard(); self.update_right_follow(); self.update_interaction(); self._position_layers()
        if self.bubble_text and time.monotonic()>=self.bubble_until:
            self.bubble_text=''; self._draw_bubble()
        self.root.after(16,self.tick)

    def close(self) -> None: self.root.destroy()
    def run(self) -> None: self.root.mainloop()


def main() -> None:
    dpi_awareness()
    try: DesktopPet().run()
    except Exception as exc:
        try: messagebox.showerror(APP_NAME,f'桌宠启动失败：\n{exc}')
        except Exception: pass
        raise


if __name__=='__main__': main()





