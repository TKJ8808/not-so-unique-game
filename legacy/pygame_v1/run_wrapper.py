# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f0c0a03a566db279f43c
import sys
import traceback
import pygame
from main import Game

def custom_excepthook(type, value, tb):
    with open('traceback.txt', 'w') as f:
        f.write(''.join(traceback.format_exception(type, value, tb)))
    sys.__excepthook__(type, value, tb)

sys.excepthook = custom_excepthook

try:
    g = Game()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    g.events()
    g.update(0.1, False, 0, 0)
    g.render()
    with open('traceback.txt', 'w') as f:
        f.write('NO CRASH')
except Exception as e:
    with open('traceback.txt', 'w') as f:
        f.write(''.join(traceback.format_exception(type(e), e, e.__traceback__)))
