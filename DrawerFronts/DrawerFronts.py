# DrawerFronts - Autodesk Fusion add-in (스케치 안에서 실행)
# 사각형 프로파일을 선택하고 서랍 개수 N, 틈(offset)을 입력하면
# 프로파일 안쪽에 서랍 앞판 사각형 N개를 같은 스케치에 그립니다.
#
# 틈 규칙: 바깥 선과의 간격 = 서랍 사이 간격 = offset (모든 틈이 동일)
#   세로 분할(기본, 좌우로 나열): 앞판 폭   = (W - (N+1) x offset) / N, 앞판 높이 = H - 2 x offset
#   가로 분할(위아래로 쌓기)    : 앞판 높이 = (H - (N+1) x offset) / N, 앞판 폭 = W - 2 x offset
# 앞판은 각각 닫힌 사각형(독립된 프로파일)으로 같은 스케치에 그려진다.

import adsk.core
import adsk.fusion
import traceback

CMD_ID = 'DrawerFronts_Create'
CMD_NAME = '서랍 앞판'
CMD_DESC = '사각형 프로파일 안에 N개의 서랍 앞판 사각형을 틈(offset)을 두고 그립니다.'
PANEL_ID = 'SketchCreatePanel'          # 스케치 > 작성(CREATE) 패널
RESOURCE_DIR = './resources'

_app = None
_ui = None
_handlers = []

TOL = 1e-6


# ---------------------------------------------------------------- 애드인 시작/종료
def run(context):
    global _app, _ui
    try:
        _app = adsk.core.Application.get()
        _ui = _app.userInterface

        cmd_def = _ui.commandDefinitions.itemById(CMD_ID)
        if not cmd_def:
            cmd_def = _ui.commandDefinitions.addButtonDefinition(
                CMD_ID, CMD_NAME, CMD_DESC, RESOURCE_DIR)

        on_created = CommandCreatedHandler()
        cmd_def.commandCreated.add(on_created)
        _handlers.append(on_created)

        panel = _ui.allToolbarPanels.itemById(PANEL_ID)
        if panel and not panel.controls.itemById(CMD_ID):
            panel.controls.addCommand(cmd_def)
    except:
        if _ui:
            _ui.messageBox('DrawerFronts 시작 실패:\n{}'.format(traceback.format_exc()))


def stop(context):
    try:
        panel = _ui.allToolbarPanels.itemById(PANEL_ID)
        if panel:
            ctrl = panel.controls.itemById(CMD_ID)
            if ctrl:
                ctrl.deleteMe()
        cmd_def = _ui.commandDefinitions.itemById(CMD_ID)
        if cmd_def:
            cmd_def.deleteMe()
    except:
        if _ui:
            _ui.messageBox('DrawerFronts 종료 실패:\n{}'.format(traceback.format_exc()))


# ---------------------------------------------------------------- 프로파일 → 사각형
def profile_rect(profile):
    """프로파일 바깥 루프가 축에 평행한 선 4개로 된 사각형이면
    스케치 좌표계의 (x0, y0, x1, y1)을 돌려주고, 아니면 None."""
    outer = None
    for loop in profile.profileLoops:
        if loop.isOuter:
            outer = loop
            break
    if outer is None or outer.profileCurves.count != 4:
        return None

    xs, ys = [], []
    for pc in outer.profileCurves:
        line = adsk.fusion.SketchLine.cast(pc.sketchEntity)
        if line is None:
            return None
        a = line.startSketchPoint.geometry
        b = line.endSketchPoint.geometry
        if abs(a.x - b.x) > TOL and abs(a.y - b.y) > TOL:
            return None                      # 기울어진 선
        xs += [a.x, b.x]
        ys += [a.y, b.y]
    return min(xs), min(ys), max(xs), max(ys)


def compute_fronts(rect, n, offset, stack_vertical):
    """앞판 사각형 목록 [(xa, ya, xb, yb), ...] (위→아래 / 왼→오른쪽 순). 계산 불가면 None."""
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    fronts = []
    if stack_vertical:
        fh = (h - (n + 1) * offset) / n
        fw = w - 2 * offset
        if fh <= TOL or fw <= TOL:
            return None
        for i in range(n):
            ytop = y1 - offset - i * (fh + offset)
            fronts.append((x0 + offset, ytop - fh, x0 + offset + fw, ytop))
    else:
        fw = (w - (n + 1) * offset) / n
        fh = h - 2 * offset
        if fw <= TOL or fh <= TOL:
            return None
        for i in range(n):
            xl = x0 + offset + i * (fw + offset)
            fronts.append((xl, y0 + offset, xl + fw, y0 + offset + fh))
    return fronts


# ---------------------------------------------------------------- 입력값
def _params(inputs):
    sel = inputs.itemById('profile')
    profile = sel.selection(0).entity if sel.selectionCount == 1 else None
    return {
        'profile': profile,
        'n': inputs.itemById('count').value,
        'offset': inputs.itemById('offset').value,
        # '가로 분할'(가로선으로 나눔) = 위아래로 쌓기, '세로 분할'(세로선으로 나눔) = 좌우로 나열
        'vertical': inputs.itemById('direction').selectedItem.name.startswith('가로 분할'),
    }


def _summary(p):
    if p['profile'] is None:
        return '사각형 프로파일을 선택하세요.'
    rect = profile_rect(p['profile'])
    if rect is None:
        return '⚠ 축에 평행한 사각형 프로파일만 지원합니다.'
    fronts = compute_fronts(rect, p['n'], p['offset'], p['vertical'])
    if fronts is None:
        return '⚠ 틈이 너무 크거나 개수가 많아 앞판을 만들 수 없습니다.'
    xa, ya, xb, yb = fronts[0]
    return ('선택 프로파일: {:.1f} x {:.1f} mm\n'
            '위치(좌하단): x={:.1f}, y={:.1f} mm\n'
            '앞판 1개: {:.2f} x {:.2f} mm  ×{}').format(
        (rect[2] - rect[0]) * 10, (rect[3] - rect[1]) * 10,
        rect[0] * 10, rect[1] * 10,
        (xb - xa) * 10, (yb - ya) * 10, p['n'])


def draw_fronts(p):
    rect = profile_rect(p['profile'])
    if rect is None:
        raise RuntimeError('축에 평행한 사각형 프로파일을 선택해 주세요.')
    fronts = compute_fronts(rect, p['n'], p['offset'], p['vertical'])
    if fronts is None:
        raise RuntimeError('틈(offset)이 너무 크거나 개수가 너무 많습니다.')

    sketch = p['profile'].parentSketch
    lines = sketch.sketchCurves.sketchLines
    P = adsk.core.Point3D.create
    sketch.isComputeDeferred = True
    try:
        for xa, ya, xb, yb in fronts:
            lines.addTwoPointRectangle(P(xa, ya, 0), P(xb, yb, 0))
    finally:
        sketch.isComputeDeferred = False
    return len(fronts)


# ---------------------------------------------------------------- 이벤트 핸들러
class CommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = adsk.core.CommandCreatedEventArgs.cast(args).command
            cmd.okButtonText = '그리기'
            inputs = cmd.commandInputs
            vi = adsk.core.ValueInput.createByString

            s = inputs.addSelectionInput('profile', '프로파일', '서랍을 만들 사각형 프로파일을 선택')
            s.addSelectionFilter('Profiles')
            s.setSelectionLimits(1, 1)

            inputs.addIntegerSpinnerCommandInput('count', '서랍 개수 (N)', 1, 100, 1, 2)
            off = inputs.addValueInput('offset', '틈 (offset)', 'mm', vi('1 mm'))
            off.tooltip = '바깥 선과의 간격이자 서랍 사이 간격입니다.'

            d = inputs.addDropDownCommandInput(
                'direction', '배치 방향',
                adsk.core.DropDownStyles.TextListDropDownStyle)
            d.listItems.add('세로 분할 (좌우로 나열)', True)
            d.listItems.add('가로 분할 (위아래로 쌓기)', False)

            summary = inputs.addTextBoxCommandInput('summary', '계산', '', 4, True)
            summary.text = _summary(_params(inputs))

            # 미리보기는 일부러 쓰지 않음: 미리보기가 스케치를 바꾸면 선택한 프로파일이
            # 다른 영역으로 다시 해석될 수 있어서, '그리기'를 누를 때 한 번만 그린다.
            for handler, event in (
                    (ExecuteHandler(), cmd.execute),
                    (PreSelectHandler(), cmd.preSelect),
                    (InputChangedHandler(), cmd.inputChanged),
                    (ValidateHandler(), cmd.validateInputs)):
                event.add(handler)
                _handlers.append(handler)
        except:
            _ui.messageBox('명령 생성 실패:\n{}'.format(traceback.format_exc()))


class ExecuteHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            draw_fronts(_params(args.command.commandInputs))
        except:
            _ui.messageBox('서랍 앞판 생성 실패:\n{}'.format(traceback.format_exc()))


class PreSelectHandler(adsk.core.SelectionEventHandler):
    """지금 편집 중인 스케치의 프로파일만 선택 가능하게 한다.
    (다른 스케치의 겹친 프로파일이 대신 잡히는 것을 막음)"""
    def notify(self, args):
        try:
            ev = adsk.core.SelectionEventArgs.cast(args)
            sketch = adsk.fusion.Sketch.cast(_app.activeEditObject)
            prof = adsk.fusion.Profile.cast(ev.selection.entity)
            if sketch and prof and prof.parentSketch.entityToken != sketch.entityToken:
                ev.isSelectable = False
        except:
            pass


class InputChangedHandler(adsk.core.InputChangedEventHandler):
    def notify(self, args):
        try:
            inputs = adsk.core.InputChangedEventArgs.cast(args).inputs
            inputs.itemById('summary').text = _summary(_params(inputs))
        except:
            pass


class ValidateHandler(adsk.core.ValidateInputsEventHandler):
    def notify(self, args):
        try:
            ev = adsk.core.ValidateInputsEventArgs.cast(args)
            inputs = ev.inputs
            p = _params(inputs)
            ok = (p['profile'] is not None and inputs.itemById('offset').isValidExpression
                  and p['offset'] >= 0)
            if ok:
                rect = profile_rect(p['profile'])
                ok = rect is not None and compute_fronts(
                    rect, p['n'], p['offset'], p['vertical']) is not None
            ev.areInputsValid = ok
        except:
            pass
