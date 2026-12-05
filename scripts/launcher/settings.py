"""Readable portable defaults. Existing keys/comments are never replaced on startup."""
from pathlib import Path

DEFAULTS = {
    'TOTK_RES_SCALE': ('1','Render scale: 0.67, 0.8, 0.9, 1, 1.5 or 2.'),
    'TOTK_DYNRES': ('0','Dynamic resolution: 0 fixed-resolution timing policy, 1 adaptive.'),
    'TOTK_SSAA': ('','3D upscaler: empty for bicubic, fetch for the game FSR 1.'),
    'TOTK_UPSCALE': ('','Window upscaler: empty for bilinear, fsr for FSR 1.'),
    'TOTK_SHARPEN': ('','Sharpening: empty off, 1 low, 0.5 medium, 0.2 high.'),
    'TOTK_FPS': ('0','Frame cap: 0 uses the game rate; 60, 90 or 120 are experimental.'),
    'TOTK_FULLSCREEN': ('auto','Window mode: auto follows RecompLauncher Big Picture, 0 windowed, 1 fullscreen.'),
    'TOTK_PC_INPUT': ('1','PC mouse and keyboard controls: 0 legacy mapping, 1 PC controls.'),
    'TOTK_MOUSE_SENS': ('2','Mouse sensitivity, from 0.1 to 10.'),
    'TOTK_GYRO': ('1','Controller gyro aiming: 0 off, 1 on.'),
    'TOTK_BACKGROUND_INPUT': ('0','Controller input while unfocused: 0 off, 1 on.'),
}

BINDINGS = {'forward':'W','back':'S','left':'A','right':'D','fire':'Mouse Left',
            'swim':'Mouse Right|Shift','jump':'Space','bomb':'F','confirm':'E|Return',
            'camera_reset':'Y','menu':'Escape','map':'M','special':'G','sub':'Q',
            'camera_left':'J','camera_right':'L','camera_up':'I','camera_down':'K'}
PAD_BINDINGS={'a':'B','b':'A','x':'Y','y':'X','ls':'Left Stick','rs':'Right Stick','l':'LB','r':'RB',
              'zl':'LT','zr':'RT','plus':'Start','minus':'Back','left':'Left','up':'Up','right':'Right','down':'Down'}


def read_flat(path):
    values={}
    if Path(path).is_file():
        for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith(('#',';')) or '=' not in line:continue
            key,value=line.split('=',1);values[key.strip()]=value.strip()
    return values


def ensure_defaults(data):
    data=Path(data);data.mkdir(parents=True,exist_ok=True)
    for filename,defaults in (
        ('recomp_settings.ini',DEFAULTS),
        ('controls.ini',{**{'key.'+k:(v,'Keys separated by |; edit here or in RecompLauncher.') for k,v in BINDINGS.items()},
                         **{'pad.'+k:(v,'SDL gamepad button (Xbox names or Cross/Circle/Square/Triangle).') for k,v in PAD_BINDINGS.items()}})):
        path=data/filename
        if not path.exists():
            try:
                with path.open('x',encoding='utf-8') as f:
                    f.write('; Inksplash3 portable settings. Unknown keys and your edits are preserved.\n\n')
                    for key,(value,comment) in defaults.items():f.write(f'; {comment}\n{key}={value}\n\n')
            except FileExistsError:pass
        else:
            existing=read_flat(path)
            missing={k:v for k,v in defaults.items() if k not in existing}
            if missing:
                with path.open('a',encoding='utf-8') as f:
                    f.write('\n; Additional portable defaults\n')
                    for key,(value,comment) in missing.items():f.write(f'; {comment}\n{key}={value}\n')


def apply_settings(env,data):
    for key,value in read_flat(Path(data)/'recomp_settings.ini').items():
        if key in DEFAULTS:env[key]=value
    if env.get('TOTK_FULLSCREEN','auto')=='auto':
        env['TOTK_FULLSCREEN']='1' if env.get('RECOMPLAUNCHER_MODE')=='bigpicture' else '0'
    env['TOTK_BINDINGS_FILE']=str(Path(data)/'controls.ini')
    pad=env.get('RECOMPLAUNCHER_PAD','').lower()
    env['TOTK_PAD_PROMPTS']=pad if pad in ('xbox','playstation') else 'switch'
