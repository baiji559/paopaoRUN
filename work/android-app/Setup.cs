using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using XbudSetup;

enum StageState
{
    Pending,
    Running,
    Done,
    Failed
}

enum ButtonIconKind
{
    None,
    Play,
    Pause
}

sealed class StageItem
{
    public string Title;
    public string Detail;
    public StageState State;
}

sealed class CampusOption
{
    public string Id;
    public string Name;
    public bool Ready;
}

sealed class RoundedButton : Control
{
    readonly float _dpi;
    bool _hover;
    bool _pressed;

    public Color NormalBackColor = Color.White;
    public Color HoverBackColor = Color.FromArgb(242, 244, 247);
    public Color PressedBackColor = Color.FromArgb(232, 235, 240);
    public Color DisabledBackColor = Color.FromArgb(234, 236, 239);
    public Color BorderColor = Color.FromArgb(220, 223, 230);
    public Color DisabledTextColor = Color.FromArgb(144, 149, 158);
    public bool HasBorder = true;
    public int CornerRadiusDp = 6;
    public ButtonIconKind IconKind = ButtonIconKind.None;

    public RoundedButton(float dpiScale)
    {
        _dpi = dpiScale;
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Selectable, true);
        Cursor = Cursors.Hand;
        ForeColor = Color.FromArgb(48, 49, 51);
        Font = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Regular);
    }

    int Dp(int px) { return (int)Math.Round(px * _dpi); }

    protected override void OnEnabledChanged(EventArgs e)
    {
        base.OnEnabledChanged(e);
        Cursor = Enabled ? Cursors.Hand : Cursors.Default;
        Invalidate();
    }

    protected override void OnMouseEnter(EventArgs e) { base.OnMouseEnter(e); _hover = true; Invalidate(); }
    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); _hover = false; _pressed = false; Invalidate(); }
    protected override void OnMouseDown(MouseEventArgs e) { base.OnMouseDown(e); if (e.Button == MouseButtons.Left && Enabled) { _pressed = true; Invalidate(); } }
    protected override void OnMouseUp(MouseEventArgs e) { base.OnMouseUp(e); if (_pressed) { _pressed = false; Invalidate(); } }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

        RectangleF rect = new RectangleF(0.5f, 0.5f, Width - 2f, Height - 2f);
        float r = Dp(CornerRadiusDp);

        Color fill = !Enabled ? DisabledBackColor : (_pressed ? PressedBackColor : (_hover ? HoverBackColor : NormalBackColor));
        Color textColor = !Enabled ? DisabledTextColor : ForeColor;

        using (GraphicsPath path = SmoothProgressBar.RoundedRect(rect, r))
        using (SolidBrush br = new SolidBrush(fill))
        {
            g.FillPath(br, path);
            if (HasBorder)
            {
                using (Pen pen = new Pen(BorderColor, Math.Max(1f, _dpi)))
                {
                    g.DrawPath(pen, path);
                }
            }
        }

        using (SolidBrush tb = new SolidBrush(textColor))
        using (StringFormat fmt = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
        {
            if (IconKind == ButtonIconKind.None)
            {
                g.DrawString(Text, Font, tb, new RectangleF(0, 0, Width, Height), fmt);
            }
            else
            {
                SizeF txtSize = g.MeasureString(Text, Font, Width, StringFormat.GenericTypographic);
                float iconSize = Dp(9);
                float gap = Dp(6);
                float totalW = iconSize + gap + txtSize.Width;
                float startX = (Width - totalW) / 2f;
                float midY = Height / 2f;

                if (IconKind == ButtonIconKind.Play)
                {
                    float triW = iconSize * 0.88f;
                    float triH = iconSize;
                    PointF[] tri = new PointF[]
                    {
                        new PointF(startX, midY - triH / 2f),
                        new PointF(startX + triW, midY),
                        new PointF(startX, midY + triH / 2f)
                    };
                    g.FillPolygon(tb, tri);
                }
                else if (IconKind == ButtonIconKind.Pause)
                {
                    float barW = Math.Max(2f, Dp(2));
                    float barH = iconSize * 0.96f;
                    float barGap = Math.Max(2f, Dp(3));
                    float leftX = startX + (iconSize - barW * 2f - barGap) / 2f;
                    g.FillRectangle(tb, leftX, midY - barH / 2f, barW, barH);
                    g.FillRectangle(tb, leftX + barW + barGap, midY - barH / 2f, barW, barH);
                }

                RectangleF textRect = new RectangleF(startX + iconSize + gap - 1f, 0, Width - (startX + iconSize + gap) + 4f, Height);
                using (StringFormat leftFmt = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
                {
                    g.DrawString(Text, Font, tb, textRect, leftFmt);
                }
            }
        }
    }
}

sealed class RoundedDropdown : Control
{
    readonly float _dpi;
    bool _hover;
    bool _open;
    bool _hasSelection;

    public Color BorderNormal = Color.FromArgb(220, 223, 230);
    public Color BorderHover = Color.FromArgb(0, 103, 192);
    public Color PlaceholderColor = Color.FromArgb(110, 119, 129);

    public bool HasSelection
    {
        get { return _hasSelection; }
        set { _hasSelection = value; Invalidate(); }
    }

    public bool DropdownOpen
    {
        get { return _open; }
        set { _open = value; Invalidate(); }
    }

    public RoundedDropdown(float dpiScale)
    {
        _dpi = dpiScale;
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Selectable, true);
        Cursor = Cursors.Hand;
        Font = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Regular);
        ForeColor = Color.FromArgb(31, 35, 40);
        BackColor = Color.White;
    }

    int Dp(int px) { return (int)Math.Round(px * _dpi); }

    protected override void OnTextChanged(EventArgs e) { base.OnTextChanged(e); Invalidate(); }
    protected override void OnMouseEnter(EventArgs e) { base.OnMouseEnter(e); _hover = true; Invalidate(); }
    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); _hover = false; Invalidate(); }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

        RectangleF rect = new RectangleF(0.5f, 0.5f, Width - 2f, Height - 2f);
        using (GraphicsPath path = SmoothProgressBar.RoundedRect(rect, Dp(6)))
        using (SolidBrush br = new SolidBrush(Color.White))
        using (Pen pen = new Pen((_hover || _open) ? BorderHover : BorderNormal, Math.Max(1f, _dpi)))
        {
            g.FillPath(br, path);
            g.DrawPath(pen, path);
        }

        Color tc = _hasSelection ? ForeColor : PlaceholderColor;
        RectangleF textRect = new RectangleF(Dp(12), 0, Width - Dp(38), Height);
        using (SolidBrush tb = new SolidBrush(tc))
        using (StringFormat fmt = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
        {
            g.DrawString(Text, Font, tb, textRect, fmt);
        }

        float cx = Width - Dp(17);
        float cy = Height / 2f - Dp(1);
        float arm = Dp(4);
        using (Pen cp = new Pen(Color.FromArgb(95, 102, 112), Math.Max(1.4f, 1.5f * _dpi)))
        {
            cp.StartCap = LineCap.Round;
            cp.EndCap = LineCap.Round;
            cp.LineJoin = LineJoin.Round;
            g.DrawLines(cp, new PointF[]
            {
                new PointF(cx - arm, cy - arm * 0.45f),
                new PointF(cx, cy + arm * 0.55f),
                new PointF(cx + arm, cy - arm * 0.45f)
            });
        }
    }
}

sealed class RoundedLogBox : Panel
{
    readonly float _dpi;
    readonly TextBox _inner;

    public RoundedLogBox(float dpiScale)
    {
        _dpi = dpiScale;
        DoubleBuffered = true;
        BackColor = Color.White;
        Padding = new Padding(Dp(12), Dp(10), Dp(10), Dp(10));

        _inner = new TextBox
        {
            BorderStyle = BorderStyle.None,
            Multiline = true,
            ReadOnly = true,
            WordWrap = true,
            ScrollBars = ScrollBars.Vertical,
            Dock = DockStyle.Fill,
            BackColor = Color.FromArgb(243, 246, 250),
            ForeColor = Color.FromArgb(31, 35, 40),
            Font = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Regular),
            TabStop = false
        };
        Controls.Add(_inner);
    }

    int Dp(int px) { return (int)Math.Round(px * _dpi); }

    public string LogText
    {
        get { return _inner.Text; }
        set
        {
            _inner.Text = value ?? "";
            _inner.SelectionStart = _inner.TextLength;
            _inner.ScrollToCaret();
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        RectangleF rect = new RectangleF(0.5f, 0.5f, Width - 2f, Height - 2f);
        using (GraphicsPath path = SmoothProgressBar.RoundedRect(rect, Dp(8)))
        using (SolidBrush br = new SolidBrush(Color.FromArgb(243, 246, 250)))
        using (Pen pen = new Pen(Color.FromArgb(217, 223, 232), Math.Max(1f, _dpi)))
        {
            g.FillPath(br, path);
            g.DrawPath(pen, path);
        }
    }
}

sealed class FramedTextBox : Panel
{
    readonly float _dpi;
    readonly TextBox _inner;
    bool _focused;

    static readonly Color BorderNormal = Color.FromArgb(220, 223, 230);
    static readonly Color BorderFocus = Color.FromArgb(0, 98, 177);

    public FramedTextBox(float dpiScale, Font font, bool centered, int maxLength)
    {
        _dpi = dpiScale;
        DoubleBuffered = true;
        BackColor = Color.White;

        _inner = new TextBox
        {
            BorderStyle = BorderStyle.None,
            BackColor = Color.White,
            ForeColor = Color.FromArgb(24, 25, 28),
            Font = font,
            TextAlign = centered ? HorizontalAlignment.Center : HorizontalAlignment.Left
        };
        if (maxLength > 0) _inner.MaxLength = maxLength;

        _inner.GotFocus += (s, e) => { _focused = true; Invalidate(); };
        _inner.LostFocus += (s, e) => { _focused = false; Invalidate(); };
        _inner.TextChanged += (s, e) => OnTextChanged(e);

        Controls.Add(_inner);
        Click += (s, e) => _inner.Focus();
    }

    int Dp(int px) { return (int)Math.Round(px * _dpi); }

    public override string Text
    {
        get { return _inner.Text; }
        set { _inner.Text = value ?? ""; }
    }

    protected override void OnLayout(LayoutEventArgs levent)
    {
        base.OnLayout(levent);
        if (_inner != null)
        {
            int padX = Dp(10);
            _inner.Left = padX;
            _inner.Width = Math.Max(Dp(20), Width - padX * 2);
            _inner.Top = Math.Max(2, (Height - _inner.Height) / 2);
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        RectangleF rect = new RectangleF(0.5f, 0.5f, Width - 2f, Height - 2f);
        using (GraphicsPath path = SmoothProgressBar.RoundedRect(rect, Dp(6)))
        using (SolidBrush br = new SolidBrush(Color.White))
        using (Pen pen = new Pen(_focused ? BorderFocus : BorderNormal, Math.Max(1f, _dpi)))
        {
            g.FillPath(br, path);
            g.DrawPath(pen, path);
        }
    }
}

sealed class TitleBarButton : Control
{
    readonly float _dpi;
    readonly bool _isClose;
    bool _hover;
    bool _pressed;

    public TitleBarButton(float dpiScale, bool isClose)
    {
        _dpi = dpiScale;
        _isClose = isClose;
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
        Cursor = Cursors.Hand;
    }

    int Dp(int px) { return (int)Math.Round(px * _dpi); }

    protected override void OnEnabledChanged(EventArgs e)
    {
        base.OnEnabledChanged(e);
        Cursor = Enabled ? Cursors.Hand : Cursors.Default;
        Invalidate();
    }

    protected override void OnMouseEnter(EventArgs e) { base.OnMouseEnter(e); _hover = true; Invalidate(); }
    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); _hover = false; _pressed = false; Invalidate(); }
    protected override void OnMouseDown(MouseEventArgs e) { base.OnMouseDown(e); if (e.Button == MouseButtons.Left && Enabled) { _pressed = true; Invalidate(); } }
    protected override void OnMouseUp(MouseEventArgs e) { base.OnMouseUp(e); if (_pressed) { _pressed = false; Invalidate(); } }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;

        Color bg = Color.FromArgb(245, 246, 248);
        Color fg = Enabled ? Color.FromArgb(78, 84, 92) : Color.FromArgb(180, 185, 192);

        if (Enabled && _hover)
        {
            if (_isClose)
            {
                bg = _pressed ? Color.FromArgb(200, 18, 34) : Color.FromArgb(232, 17, 35);
                fg = Color.White;
            }
            else
            {
                bg = _pressed ? Color.FromArgb(215, 219, 226) : Color.FromArgb(229, 231, 235);
            }
        }

        using (SolidBrush br = new SolidBrush(bg))
        {
            g.FillRectangle(br, 0, 0, Width, Height);
        }

        float cx = Width / 2f;
        float cy = Height / 2f;
        using (Pen pen = new Pen(fg, Math.Max(1.2f, 1.3f * _dpi)))
        {
            if (_isClose)
            {
                float r = Dp(5);
                g.DrawLine(pen, cx - r, cy - r, cx + r, cy + r);
                g.DrawLine(pen, cx + r, cy - r, cx - r, cy + r);
            }
            else
            {
                float r = Dp(5);
                g.DrawLine(pen, cx - r, cy, cx + r, cy);
            }
        }
    }
}

sealed class SmoothProgressBar : Control
{
    int _value;
    public int Value
    {
        get { return _value; }
        set
        {
            int clamped = Math.Max(0, Math.Min(100, value));
            if (_value != clamped)
            {
                _value = clamped;
                Invalidate();
            }
        }
    }

    public SmoothProgressBar()
    {
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        RectangleF track = new RectangleF(0, 0, Width - 1, Height - 1);
        float r = Math.Min(track.Height / 2f, 3f);
        using (GraphicsPath trackPath = RoundedRect(track, r))
        using (SolidBrush bg = new SolidBrush(Color.FromArgb(234, 236, 239)))
        {
            g.FillPath(bg, trackPath);
        }
        if (_value > 0)
        {
            float fillW = Math.Max(Height, (Width - 1) * (_value / 100f));
            RectangleF fill = new RectangleF(0, 0, Math.Min(Width - 1, fillW), Height - 1);
            using (GraphicsPath fillPath = RoundedRect(fill, r))
            using (SolidBrush fg = new SolidBrush(Color.FromArgb(0, 98, 177)))
            {
                g.FillPath(fg, fillPath);
            }
        }
    }

    internal static GraphicsPath RoundedRect(RectangleF rect, float radius)
    {
        GraphicsPath path = new GraphicsPath();
        float d = radius * 2f;
        if (d <= 0.5f)
        {
            path.AddRectangle(rect);
            return path;
        }
        path.AddArc(rect.X, rect.Y, d, d, 180, 90);
        path.AddArc(rect.Right - d, rect.Y, d, d, 270, 90);
        path.AddArc(rect.Right - d, rect.Bottom - d, d, d, 0, 90);
        path.AddArc(rect.X, rect.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }
}

sealed class StageChecklistControl : Control
{
    readonly StageItem[] _items;
    readonly float _dpi;
    readonly Timer _timer;
    float _spinAngle;

    static readonly Color Ink = Color.FromArgb(24, 25, 28);
    static readonly Color Muted = Color.FromArgb(117, 120, 123);
    static readonly Color PendingText = Color.FromArgb(138, 143, 153);
    static readonly Color BlueAccent = Color.FromArgb(0, 98, 177);
    static readonly Color RunningFill = Color.FromArgb(240, 246, 252);
    static readonly Color RunningBorder = Color.FromArgb(153, 196, 232);
    static readonly Color PendingFill = Color.FromArgb(250, 251, 252);
    static readonly Color PendingBorder = Color.FromArgb(234, 236, 239);
    static readonly Color DoneBorder = Color.FromArgb(229, 231, 235);
    static readonly Color DoneHalo = Color.FromArgb(230, 246, 236);
    static readonly Color DoneGreen = Color.FromArgb(24, 160, 88);
    static readonly Color FailedFill = Color.FromArgb(254, 243, 242);
    static readonly Color FailedBorder = Color.FromArgb(254, 205, 202);
    static readonly Color FailedRed = Color.FromArgb(238, 83, 79);
    static readonly Color FailedText = Color.FromArgb(217, 45, 32);

    public StageChecklistControl(float dpiScale)
    {
        _dpi = dpiScale;
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
        BackColor = Color.White;

        _items = new[]
        {
            new StageItem { Title = "1. 安装环境核验", Detail = "核验目标安装目录与 MuMu 模拟器路径", State = StageState.Pending },
            new StageItem { Title = "2. 运行环境释放", Detail = "释放便携运行库与完整 Python 源码", State = StageState.Pending },
            new StageItem { Title = "3. 模拟器与识别就绪", Detail = "连接 MuMu 模拟器并核对中文识别组件", State = StageState.Pending },
            new StageItem { Title = "4. 本地后台服务桥接", Detail = "启动本机后台服务并建立端口映射", State = StageState.Pending },
            new StageItem { Title = "5. 安卓端安装与唤醒", Detail = "安装校园跑助手应用并自动打开界面", State = StageState.Pending }
        };

        _timer = new Timer { Interval = 50 };
        _timer.Tick += (s, e) =>
        {
            _spinAngle = (_spinAngle + 18f) % 360f;
            Invalidate();
        };
    }

    int Dp(int px) { return (int)Math.Round(px * _dpi); }

    public void Reset()
    {
        string[] defaults =
        {
            "核验目标安装目录与 MuMu 模拟器路径",
            "释放便携运行库与完整 Python 源码",
            "连接 MuMu 模拟器并核对中文识别组件",
            "启动本机后台服务并建立端口映射",
            "安装校园跑助手应用并自动打开界面"
        };
        for (int i = 0; i < _items.Length; i++)
        {
            _items[i].State = StageState.Pending;
            _items[i].Detail = defaults[i];
        }
        _timer.Stop();
        Invalidate();
    }

    public void SetStage(int oneBasedIndex, StageState state, string detail)
    {
        int idx = oneBasedIndex - 1;
        if (idx < 0 || idx >= _items.Length) return;
        _items[idx].State = state;
        if (!string.IsNullOrWhiteSpace(detail)) _items[idx].Detail = detail;

        bool anyRunning = false;
        for (int i = 0; i < _items.Length; i++)
        {
            if (_items[i].State == StageState.Running) { anyRunning = true; break; }
        }
        if (anyRunning)
        {
            if (!_timer.Enabled) _timer.Start();
        }
        else
        {
            _timer.Stop();
        }
        Invalidate();
    }

    public int MarkActiveAsFailed(string errorMessage)
    {
        int target = 0;
        for (int i = 0; i < _items.Length; i++)
        {
            if (_items[i].State == StageState.Running || _items[i].State == StageState.Pending)
            {
                target = i;
                break;
            }
            target = i;
        }
        _items[target].State = StageState.Failed;
        if (!string.IsNullOrWhiteSpace(errorMessage))
        {
            _items[target].Detail = errorMessage.Replace("\r", " ").Replace("\n", " ").Trim();
        }
        _timer.Stop();
        Invalidate();
        return target + 1;
    }

    public int DoneCount()
    {
        int count = 0;
        for (int i = 0; i < _items.Length; i++)
        {
            if (_items[i].State == StageState.Done) count++;
        }
        return count;
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) _timer.Dispose();
        base.Dispose(disposing);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

        int rowH = Dp(52);
        int gap = Dp(7);
        int radius = Dp(8);
        int iconSize = Dp(22);

        using (Font titleFont = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Bold))
        using (Font pendingTitleFont = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Regular))
        using (Font detailFont = new Font("Microsoft YaHei UI", 8.5f, FontStyle.Regular))
        using (Font badgeFont = new Font("Microsoft YaHei UI", 8.5f, FontStyle.Bold))
        using (StringFormat ellipsisFmt = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
        using (StringFormat rightFmt = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
        {
            for (int i = 0; i < _items.Length; i++)
            {
                StageItem item = _items[i];
                int y = i * (rowH + gap);
                RectangleF card = new RectangleF(0.5f, y + 0.5f, Width - 2f, rowH - 1f);

                Color fillColor = PendingFill;
                Color borderColor = PendingBorder;
                if (item.State == StageState.Running) { fillColor = RunningFill; borderColor = RunningBorder; }
                else if (item.State == StageState.Done) { fillColor = Color.White; borderColor = DoneBorder; }
                else if (item.State == StageState.Failed) { fillColor = FailedFill; borderColor = FailedBorder; }

                using (GraphicsPath cardPath = SmoothProgressBar.RoundedRect(card, radius))
                using (SolidBrush cardBrush = new SolidBrush(fillColor))
                using (Pen cardPen = new Pen(borderColor, Math.Max(1f, _dpi)))
                {
                    g.FillPath(cardBrush, cardPath);
                    g.DrawPath(cardPen, cardPath);
                }

                float iconX = Dp(14);
                float iconY = y + (rowH - iconSize) / 2f;
                RectangleF iconRect = new RectangleF(iconX, iconY, iconSize, iconSize);

                if (item.State == StageState.Pending)
                {
                    using (Pen ringPen = new Pen(Color.FromArgb(208, 213, 221), Math.Max(1.5f, 1.7f * _dpi)))
                    {
                        g.DrawEllipse(ringPen, iconRect);
                    }
                }
                else if (item.State == StageState.Running)
                {
                    using (Pen trackPen = new Pen(Color.FromArgb(214, 232, 250), Math.Max(2f, 2.3f * _dpi)))
                    using (Pen spinPen = new Pen(BlueAccent, Math.Max(2f, 2.4f * _dpi)))
                    {
                        spinPen.StartCap = LineCap.Round;
                        spinPen.EndCap = LineCap.Round;
                        g.DrawEllipse(trackPen, iconRect);
                        g.DrawArc(spinPen, iconRect, _spinAngle, 110f);
                    }
                }
                else if (item.State == StageState.Done)
                {
                    float haloPad = Dp(4);
                    RectangleF haloRect = new RectangleF(iconX - haloPad, iconY - haloPad, iconSize + haloPad * 2f, iconSize + haloPad * 2f);
                    using (SolidBrush haloBrush = new SolidBrush(DoneHalo))
                    using (SolidBrush doneBrush = new SolidBrush(DoneGreen))
                    using (Pen checkPen = new Pen(Color.White, Math.Max(2f, 2.2f * _dpi)))
                    {
                        checkPen.StartCap = LineCap.Round;
                        checkPen.EndCap = LineCap.Round;
                        checkPen.LineJoin = LineJoin.Round;
                        g.FillEllipse(haloBrush, haloRect);
                        g.FillEllipse(doneBrush, iconRect);
                        PointF p1 = new PointF(iconX + iconSize * 0.27f, iconY + iconSize * 0.53f);
                        PointF p2 = new PointF(iconX + iconSize * 0.44f, iconY + iconSize * 0.70f);
                        PointF p3 = new PointF(iconX + iconSize * 0.74f, iconY + iconSize * 0.33f);
                        g.DrawLines(checkPen, new[] { p1, p2, p3 });
                    }
                }
                else
                {
                    using (SolidBrush errBrush = new SolidBrush(FailedRed))
                    using (Pen xPen = new Pen(Color.White, Math.Max(2f, 2.1f * _dpi)))
                    {
                        xPen.StartCap = LineCap.Round;
                        xPen.EndCap = LineCap.Round;
                        g.FillEllipse(errBrush, iconRect);
                        float m = iconSize * 0.30f;
                        g.DrawLine(xPen, iconX + m, iconY + m, iconX + iconSize - m, iconY + iconSize - m);
                        g.DrawLine(xPen, iconX + iconSize - m, iconY + m, iconX + m, iconY + iconSize - m);
                    }
                }

                float textX = Dp(48);
                float badgeW = Dp(64);
                float textW = Math.Max(Dp(120), Width - textX - badgeW - Dp(16));

                Color titleColor = item.State == StageState.Pending ? Muted : (item.State == StageState.Failed ? FailedText : Ink);
                Font activeTitleFont = item.State == StageState.Pending ? pendingTitleFont : titleFont;
                using (SolidBrush tBrush = new SolidBrush(titleColor))
                {
                    g.DrawString(item.Title, activeTitleFont, tBrush, new RectangleF(textX, y + Dp(6), textW, Dp(20)), ellipsisFmt);
                }

                Color subColor = item.State == StageState.Failed ? FailedText : (item.State == StageState.Running ? BlueAccent : Muted);
                using (SolidBrush dBrush = new SolidBrush(subColor))
                {
                    g.DrawString(item.Detail, detailFont, dBrush, new RectangleF(textX, y + Dp(26), textW, Dp(19)), ellipsisFmt);
                }

                string badgeText = "等待中";
                Color badgeColor = PendingText;
                if (item.State == StageState.Running) { badgeText = "进行中"; badgeColor = BlueAccent; }
                else if (item.State == StageState.Done) { badgeText = "已完成"; badgeColor = DoneGreen; }
                else if (item.State == StageState.Failed) { badgeText = "未通过"; badgeColor = FailedRed; }

                using (SolidBrush bBrush = new SolidBrush(badgeColor))
                {
                    g.DrawString(badgeText, badgeFont, bBrush, new RectangleF(Width - badgeW - Dp(14), y, badgeW, rowH), rightFmt);
                }
            }
        }
    }
}

class SetupForm : Form
{
    readonly float _dpi;
    readonly string _metaText;

    Panel titleBar;
    TitleBarButton minBtn, closeBtn;

    Panel inputPanel, deployPanel, controlPanel;

    FramedTextBox baseBox, mumuBox;
    RoundedButton browseBaseBtn, browseMuMuBtn, inputCancelBtn, deployBtn;

    Label deployTitle, deployPctLabel, deploySub;
    SmoothProgressBar deployProgress;
    StageChecklistControl checklist;
    RoundedButton retryBtn, finishBtn;

    RoundedDropdown schoolDropdown;
    RoundedButton ctrlStartBtn, ctrlPauseBtn, ctrlResumeBtn;
    RoundedLogBox ctrlLogBox;
    ContextMenuStrip schoolMenu;
    readonly List<CampusOption> campusOptions = new List<CampusOption>();
    readonly List<string> controlLines = new List<string>();
    readonly HashSet<string> seenBackendLogs = new HashSet<string>(StringComparer.Ordinal);
    Timer controlTimer;
    bool pollingControl;
    bool bridgeStarting;
    bool controlViewActive;
    bool deploySucceeded;
    string selectedCampusId = "";
    string lastBackendPhase = "idle";
    string activeBaseRoot = "";
    string activeMumuRoot = "";

    bool installing = false;

    static readonly Color ShellBg = Color.FromArgb(245, 246, 248);
    static readonly Color ShellBorder = Color.FromArgb(208, 213, 221);
    static readonly Color DividerColor = Color.FromArgb(230, 232, 236);
    static readonly Color FooterMeta = Color.FromArgb(138, 143, 153);
    static readonly Color BlueAccent = Color.FromArgb(0, 98, 177);
    static readonly Color BlueHover = Color.FromArgb(0, 82, 150);
    static readonly Color BluePressed = Color.FromArgb(0, 67, 125);
    static readonly Color CtrlBlue = Color.FromArgb(0, 103, 192);
    static readonly Color CtrlBlueHover = Color.FromArgb(0, 90, 158);
    static readonly Color CtrlBluePressed = Color.FromArgb(0, 76, 135);

    [DllImport("user32.dll")]
    static extern bool ReleaseCapture();
    [DllImport("user32.dll")]
    static extern IntPtr SendMessage(IntPtr hWnd, int msg, int wParam, int lParam);
    [DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

    int Dp(int px) { return (int)Math.Round(px * _dpi); }

    public SetupForm(bool forceSetup, bool previewMode)
    {
        using (Graphics g = CreateGraphics())
        {
            _dpi = Math.Max(1f, g.DpiX / 96f);
        }

        _metaText = BuildMetaText();
        AutoScaleMode = AutoScaleMode.None;
        FormBorderStyle = FormBorderStyle.None;
        Text = "校园跑助手 安装程序";
        ClientSize = new Size(Dp(580), Dp(390));
        StartPosition = FormStartPosition.CenterScreen;
        MaximizeBox = false;
        MinimizeBox = true;
        Font = new Font("Microsoft YaHei UI", 9.5f);
        BackColor = Color.White;
        DoubleBuffered = true;
        Icon = CreateAppIcon();

        BuildTitleBar();
        BuildInputPanel();
        BuildDeployPanel();
        BuildControlPanel();

        Controls.Add(titleBar);
        Controls.Add(inputPanel);
        Controls.Add(deployPanel);
        Controls.Add(controlPanel);

        activeBaseRoot = baseBox.Text.Trim();
        activeMumuRoot = mumuBox.Text.Trim();
        bool hasInstalledBundle = SetupEnv.HasSuccessfulInstallation(activeBaseRoot, Program.AppVersion);

        if (!forceSetup && !previewMode && hasInstalledBundle)
        {
            ShowControlPanelView(false);
            string capturedRoot = activeBaseRoot;
            string capturedExe = Assembly.GetExecutingAssembly().Location;
            Task.Run(() =>
            {
                try { SetupEnv.CleanupOldVersions(capturedRoot, Program.AppVersion, capturedExe); }
                catch { }
            });
        }
        else
        {
            ShowInputView();
        }

        Shown += (s, e) =>
        {
            if (controlPanel.Visible && !previewMode)
            {
                StartControlPolling();
            }
        };
        FormClosing += (s, e) =>
        {
            if (installing) e.Cancel = true;
            else if (controlTimer != null) controlTimer.Stop();
        };
    }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        try
        {
            int pref = 2; // DWMWCP_ROUND on Windows 11
            DwmSetWindowAttribute(Handle, 33, ref pref, sizeof(int));
        }
        catch { }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        using (Pen p = new Pen(ShellBorder, 1f))
        {
            e.Graphics.DrawRectangle(p, 0, 0, Width - 1, Height - 1);
        }
    }

    static string BuildMetaText()
    {
        try
        {
            string exePath = Assembly.GetExecutingAssembly().Location;
            if (!string.IsNullOrEmpty(exePath) && File.Exists(exePath))
            {
                double mb = new FileInfo(exePath).Length / (1024.0 * 1024.0);
                return "v" + Program.AppVersion + " · " + mb.ToString("F1") + " MB";
            }
        }
        catch { }
        return "v" + Program.AppVersion;
    }

    Icon CreateAppIcon()
    {
        int sz = 32;
        using (Bitmap bmp = new Bitmap(sz, sz, PixelFormat.Format32bppArgb))
        using (Graphics g = Graphics.FromImage(bmp))
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Color.Transparent);
            using (GraphicsPath bgPath = SmoothProgressBar.RoundedRect(new RectangleF(1, 1, sz - 2, sz - 2), 7))
            using (SolidBrush bg = new SolidBrush(BlueAccent))
            {
                g.FillPath(bg, bgPath);
            }
            using (Pen p = new Pen(Color.White, 3.0f))
            {
                p.StartCap = LineCap.Round;
                p.EndCap = LineCap.Round;
                p.LineJoin = LineJoin.Round;
                g.DrawLines(p, new[] { new PointF(9, 23), new PointF(16, 8), new PointF(23, 23) });
                g.DrawLine(p, new PointF(11.5f, 18), new PointF(20.5f, 18));
            }
            return Icon.FromHandle(bmp.GetHicon());
        }
    }

    void DragWindow(object sender, MouseEventArgs e)
    {
        if (e.Button == MouseButtons.Left)
        {
            ReleaseCapture();
            SendMessage(Handle, 0xA1, 0x2, 0);
        }
    }

    void BuildTitleBar()
    {
        int barH = Dp(38);
        titleBar = new Panel
        {
            Left = 1,
            Top = 1,
            Width = Dp(580) - 2,
            Height = barH,
            BackColor = ShellBg
        };
        titleBar.Paint += (s, e) =>
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            int iconSz = Dp(20);
            int ix = Dp(15);
            int iy = (barH - iconSz) / 2;
            if (controlViewActive)
            {
                using (SolidBrush rb = new SolidBrush(CtrlBlue))
                using (Pen rp = new Pen(CtrlBlue, Math.Max(2f, 2.1f * _dpi)))
                {
                    rp.StartCap = LineCap.Round;
                    rp.EndCap = LineCap.Round;
                    rp.LineJoin = LineJoin.Round;
                    float sc = iconSz / 20f;
                    // Runner head
                    g.FillEllipse(rb, ix + 11.5f * sc, iy + 2.0f * sc, 4.2f * sc, 4.2f * sc);
                    // Torso
                    g.DrawLine(rp, ix + 12.2f * sc, iy + 6.8f * sc, ix + 9.2f * sc, iy + 12.4f * sc);
                    // Forward and back arms
                    g.DrawLines(rp, new PointF[]
                    {
                        new PointF(ix + 5.8f * sc, iy + 9.2f * sc),
                        new PointF(ix + 11.2f * sc, iy + 8.0f * sc),
                        new PointF(ix + 16.0f * sc, iy + 10.6f * sc)
                    });
                    // Front and back legs
                    g.DrawLines(rp, new PointF[]
                    {
                        new PointF(ix + 14.5f * sc, iy + 17.8f * sc),
                        new PointF(ix + 11.5f * sc, iy + 14.2f * sc),
                        new PointF(ix + 9.2f * sc, iy + 12.4f * sc),
                        new PointF(ix + 5.0f * sc, iy + 17.5f * sc)
                    });
                }
            }
            else
            {
                using (GraphicsPath bgPath = SmoothProgressBar.RoundedRect(new RectangleF(ix, iy, iconSz, iconSz), Dp(5)))
                using (SolidBrush bg = new SolidBrush(BlueAccent))
                {
                    g.FillPath(bg, bgPath);
                }
                using (Pen ap = new Pen(Color.White, Math.Max(1.6f, 1.8f * _dpi)))
                {
                    ap.StartCap = LineCap.Round;
                    ap.EndCap = LineCap.Round;
                    ap.LineJoin = LineJoin.Round;
                    float cx = ix + iconSz / 2f;
                    float topY = iy + iconSz * 0.24f;
                    float botY = iy + iconSz * 0.74f;
                    float span = iconSz * 0.25f;
                    g.DrawLines(ap, new[]
                    {
                        new PointF(cx - span, botY),
                        new PointF(cx, topY),
                        new PointF(cx + span, botY)
                    });
                    g.DrawLine(ap, new PointF(cx - span * 0.62f, iy + iconSz * 0.56f), new PointF(cx + span * 0.62f, iy + iconSz * 0.56f));
                }
            }

            using (Font f = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Regular))
            using (SolidBrush tb = new SolidBrush(Color.FromArgb(31, 35, 41)))
            using (StringFormat fmt = new StringFormat { LineAlignment = StringAlignment.Center })
            {
                string barText = controlViewActive ? "校园跑" : "校园跑助手 安装程序";
                g.DrawString(barText, f, tb, new RectangleF(ix + iconSz + Dp(8), 0, Dp(280), barH), fmt);
            }

            using (Pen div = new Pen(DividerColor, 1f))
            {
                g.DrawLine(div, 0, barH - 1, titleBar.Width, barH - 1);
            }
        };
        titleBar.MouseDown += DragWindow;

        int btnW = Dp(42);
        closeBtn = new TitleBarButton(_dpi, true)
        {
            Left = titleBar.Width - btnW,
            Top = 0,
            Width = btnW,
            Height = barH - 1
        };
        closeBtn.Click += (s, e) => { if (!installing) Close(); };

        minBtn = new TitleBarButton(_dpi, false)
        {
            Left = titleBar.Width - btnW * 2,
            Top = 0,
            Width = btnW,
            Height = barH - 1
        };
        minBtn.Click += (s, e) => WindowState = FormWindowState.Minimized;

        titleBar.Controls.AddRange(new Control[] { minBtn, closeBtn });
    }

    Panel CreateFooter(int topY, out Label metaLabel)
    {
        Panel footer = new Panel
        {
            Left = 0,
            Top = topY,
            Width = Dp(580) - 2,
            Height = Dp(56),
            BackColor = ShellBg
        };
        footer.Paint += (s, e) =>
        {
            using (Pen p = new Pen(DividerColor, 1f))
            {
                e.Graphics.DrawLine(p, 0, 0, footer.Width, 0);
            }
        };
        metaLabel = new Label
        {
            Left = Dp(27),
            Top = 0,
            Width = Dp(220),
            Height = Dp(56),
            TextAlign = ContentAlignment.MiddleLeft,
            ForeColor = FooterMeta,
            BackColor = ShellBg,
            Font = new Font("Microsoft YaHei UI", 9.5f),
            Text = _metaText
        };
        footer.Controls.Add(metaLabel);
        return footer;
    }

    RoundedButton CreatePrimaryBlueButton(string text, int left, int top, int width)
    {
        return new RoundedButton(_dpi)
        {
            Left = left,
            Top = top,
            Width = width,
            Height = Dp(34),
            Text = text,
            NormalBackColor = BlueAccent,
            HoverBackColor = BlueHover,
            PressedBackColor = BluePressed,
            HasBorder = false,
            ForeColor = Color.White
        };
    }

    RoundedButton CreateSecondaryWhiteButton(string text, int left, int top, int width)
    {
        return new RoundedButton(_dpi)
        {
            Left = left,
            Top = top,
            Width = width,
            Height = Dp(34),
            Text = text,
            NormalBackColor = Color.White,
            HoverBackColor = Color.FromArgb(242, 244, 247),
            PressedBackColor = Color.FromArgb(232, 235, 240),
            HasBorder = true,
            ForeColor = Color.FromArgb(48, 49, 51)
        };
    }

    void BuildInputPanel()
    {
        int bodyH = Dp(390) - Dp(38) - 2;
        inputPanel = new Panel
        {
            Left = 1,
            Top = Dp(38) + 1,
            Width = Dp(580) - 2,
            Height = bodyH,
            BackColor = Color.White,
            Visible = false
        };

        int leftX = Dp(27);
        int contentW = Dp(524);

        Label header = new Label
        {
            Left = leftX,
            Top = Dp(26),
            Width = contentW,
            Height = Dp(28),
            Font = new Font("Microsoft YaHei UI", 14f, FontStyle.Bold),
            ForeColor = Color.FromArgb(24, 25, 28),
            Text = "校园跑助手 一键部署"
        };

        Label subtitle = new Label
        {
            Left = leftX,
            Top = Dp(58),
            Width = contentW,
            Height = Dp(22),
            Font = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Regular),
            ForeColor = Color.FromArgb(117, 120, 123),
            Text = "选择安装目录与 MuMu 模拟器目录，点击下方按钮即可直接部署使用"
        };

        Panel divider = new Panel
        {
            Left = leftX,
            Top = Dp(92),
            Width = contentW,
            Height = 1,
            BackColor = Color.FromArgb(240, 242, 245)
        };

        Label baseLbl = new Label
        {
            Left = leftX,
            Top = Dp(116),
            Width = Dp(98),
            Height = Dp(34),
            TextAlign = ContentAlignment.MiddleLeft,
            ForeColor = Color.FromArgb(24, 25, 28),
            Text = "安装目录"
        };
        baseBox = new FramedTextBox(_dpi, new Font("Microsoft YaHei UI", 9.5f), false, 0)
        {
            Left = Dp(128),
            Top = Dp(116),
            Width = Dp(334),
            Height = Dp(34),
            Text = SetupEnv.SelectDefaultBaseRoot()
        };
        browseBaseBtn = CreateSecondaryWhiteButton("浏览", Dp(472), Dp(116), Dp(79));
        browseBaseBtn.Click += (s, e) => PickFolder(baseBox, "选择程序安装根目录");

        Label mumuLbl = new Label
        {
            Left = leftX,
            Top = Dp(168),
            Width = Dp(98),
            Height = Dp(34),
            TextAlign = ContentAlignment.MiddleLeft,
            ForeColor = Color.FromArgb(24, 25, 28),
            Text = "模拟器目录"
        };
        mumuBox = new FramedTextBox(_dpi, new Font("Microsoft YaHei UI", 9.5f), false, 0)
        {
            Left = Dp(128),
            Top = Dp(168),
            Width = Dp(334),
            Height = Dp(34),
            Text = SetupEnv.DetectMuMuRoot(baseBox.Text)
        };
        browseMuMuBtn = CreateSecondaryWhiteButton("选择", Dp(472), Dp(168), Dp(79));
        browseMuMuBtn.Click += (s, e) => PickFolder(mumuBox, "选择 MuMu 模拟器根目录（包含 nx_main\\mumu-cli.exe）");

        Label note = new Label
        {
            Left = leftX,
            Top = Dp(222),
            Width = contentW,
            Height = Dp(24),
            ForeColor = Color.FromArgb(138, 143, 153),
            Font = new Font("Microsoft YaHei UI", 8.5f),
            Text = "已自动识别安装路径与 MuMu 模拟器目录，点击“一键部署”即可直接安装并启动。"
        };

        int whiteH = bodyH - Dp(56);
        Label meta;
        Panel footer = CreateFooter(whiteH, out meta);
        int rightEdge = footer.Width - Dp(23);
        int gap = Dp(10);
        deployBtn = CreatePrimaryBlueButton("一键部署", rightEdge - Dp(108), Dp(11), Dp(108));
        inputCancelBtn = CreateSecondaryWhiteButton("取消", rightEdge - Dp(108) - gap - Dp(88), Dp(11), Dp(88));
        inputCancelBtn.Click += (s, e) => Close();
        deployBtn.Click += async (s, e) => await StartInstallAsync();
        footer.Controls.AddRange(new Control[] { inputCancelBtn, deployBtn });

        inputPanel.Controls.AddRange(new Control[]
        {
            header, subtitle, divider,
            baseLbl, baseBox, browseBaseBtn, mumuLbl, mumuBox, browseMuMuBtn, note, footer
        });
    }

    void BuildDeployPanel()
    {
        int bodyH = Dp(496) - Dp(38) - 2;
        deployPanel = new Panel
        {
            Left = 1,
            Top = Dp(38) + 1,
            Width = Dp(580) - 2,
            Height = bodyH,
            BackColor = Color.White,
            Visible = false
        };

        int leftX = Dp(27);
        int contentW = Dp(524);

        deployTitle = new Label
        {
            Left = leftX,
            Top = Dp(18),
            Width = Dp(440),
            Height = Dp(28),
            Font = new Font("Microsoft YaHei UI", 13.5f, FontStyle.Bold),
            ForeColor = Color.FromArgb(24, 25, 28),
            Text = "正在部署运行环境 (0 / 5)"
        };

        deployPctLabel = new Label
        {
            Left = leftX + contentW - Dp(76),
            Top = Dp(18),
            Width = Dp(76),
            Height = Dp(28),
            TextAlign = ContentAlignment.MiddleRight,
            Font = new Font("Microsoft YaHei UI", 11f, FontStyle.Bold),
            ForeColor = BlueAccent,
            Text = "0%"
        };

        deploySub = new Label
        {
            Left = leftX,
            Top = Dp(48),
            Width = contentW,
            Height = Dp(24),
            ForeColor = Color.FromArgb(117, 120, 123),
            Text = "请勿关闭窗口，完成一类任务后会自动打勾。"
        };

        deployProgress = new SmoothProgressBar
        {
            Left = leftX,
            Top = Dp(78),
            Width = contentW,
            Height = Dp(6),
            Value = 0
        };

        checklist = new StageChecklistControl(_dpi)
        {
            Left = leftX,
            Top = Dp(96),
            Width = contentW,
            Height = Dp(292)
        };

        int whiteH = bodyH - Dp(56);
        Label meta;
        Panel footer = CreateFooter(whiteH, out meta);
        int rightEdge = footer.Width - Dp(23);
        int gap = Dp(10);
        finishBtn = CreateSecondaryWhiteButton("正在部署…", rightEdge - Dp(104), Dp(11), Dp(104));
        finishBtn.Enabled = false;
        finishBtn.Click += (s, e) =>
        {
            if (deploySucceeded)
            {
                activeBaseRoot = Path.GetFullPath(baseBox.Text.Trim());
                activeMumuRoot = mumuBox.Text.Trim();
                ShowControlPanelView(false);
                StartControlPolling();
            }
            else
            {
                Close();
            }
        };

        retryBtn = CreateSecondaryWhiteButton("返回修改重试", rightEdge - Dp(104) - gap - Dp(122), Dp(11), Dp(122));
        retryBtn.Visible = false;
        retryBtn.Click += (s, e) => ShowInputView();

        footer.Controls.AddRange(new Control[] { retryBtn, finishBtn });
        deployPanel.Controls.AddRange(new Control[]
        {
            deployTitle, deployPctLabel, deploySub, deployProgress, checklist, footer
        });
    }

    void BuildControlPanel()
    {
        int bodyW = Dp(460) - 2;
        int bodyH = Dp(380) - Dp(38) - 2;
        controlPanel = new Panel
        {
            Left = 1,
            Top = Dp(38) + 1,
            Width = bodyW,
            Height = bodyH,
            BackColor = Color.White,
            Visible = false
        };

        int leftX = Dp(24);
        int contentW = bodyW - Dp(48);

        Label schoolLbl = new Label
        {
            Left = leftX,
            Top = Dp(16),
            Width = contentW,
            Height = Dp(22),
            Font = new Font("Microsoft YaHei UI", 10f, FontStyle.Regular),
            ForeColor = Color.FromArgb(31, 35, 40),
            Text = "选择学校"
        };

        schoolMenu = new ContextMenuStrip();
        schoolMenu.Font = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Regular);
        schoolMenu.ShowImageMargin = false;
        schoolMenu.BackColor = Color.White;
        schoolMenu.Closed += (s, e) => { schoolDropdown.DropdownOpen = false; };

        schoolDropdown = new RoundedDropdown(_dpi)
        {
            Left = leftX,
            Top = Dp(44),
            Width = contentW,
            Height = Dp(38),
            Text = "请选择学校",
            HasSelection = false
        };
        schoolDropdown.Click += (s, e) => OpenSchoolMenu();

        int btnTop = Dp(96);
        int btnGap = Dp(10);
        int btnW = (contentW - btnGap * 2) / 3;
        int rightW = contentW - btnW * 2 - btnGap * 2;
        int btnH = Dp(36);

        ctrlStartBtn = new RoundedButton(_dpi)
        {
            Left = leftX,
            Top = btnTop,
            Width = btnW,
            Height = btnH,
            Text = "开始",
            IconKind = ButtonIconKind.Play,
            NormalBackColor = CtrlBlue,
            HoverBackColor = CtrlBlueHover,
            PressedBackColor = CtrlBluePressed,
            HasBorder = false,
            ForeColor = Color.White
        };
        ctrlStartBtn.Click += async (s, e) => await TriggerStartAsync();

        ctrlPauseBtn = new RoundedButton(_dpi)
        {
            Left = leftX + btnW + btnGap,
            Top = btnTop,
            Width = btnW,
            Height = btnH,
            Text = "暂停",
            IconKind = ButtonIconKind.Pause,
            NormalBackColor = Color.White,
            HoverBackColor = Color.FromArgb(243, 246, 250),
            PressedBackColor = Color.FromArgb(232, 236, 242),
            BorderColor = Color.FromArgb(208, 215, 222),
            HasBorder = true,
            ForeColor = Color.FromArgb(31, 35, 40)
        };
        ctrlPauseBtn.Click += async (s, e) => await TriggerStopAsync();

        ctrlResumeBtn = new RoundedButton(_dpi)
        {
            Left = leftX + (btnW + btnGap) * 2,
            Top = btnTop,
            Width = rightW,
            Height = btnH,
            Text = "继续",
            IconKind = ButtonIconKind.Play,
            NormalBackColor = Color.White,
            HoverBackColor = Color.FromArgb(243, 246, 250),
            PressedBackColor = Color.FromArgb(232, 236, 242),
            BorderColor = Color.FromArgb(208, 215, 222),
            HasBorder = true,
            ForeColor = Color.FromArgb(31, 35, 40)
        };
        ctrlResumeBtn.Click += async (s, e) => await TriggerResumeAsync();

        Label logLbl = new Label
        {
            Left = leftX,
            Top = Dp(148),
            Width = contentW,
            Height = Dp(22),
            Font = new Font("Microsoft YaHei UI", 10f, FontStyle.Regular),
            ForeColor = Color.FromArgb(31, 35, 40),
            Text = "日志"
        };

        ctrlLogBox = new RoundedLogBox(_dpi)
        {
            Left = leftX,
            Top = Dp(176),
            Width = contentW,
            Height = bodyH - Dp(196)
        };

        controlPanel.Controls.AddRange(new Control[]
        {
            schoolLbl, schoolDropdown, ctrlStartBtn, ctrlPauseBtn, ctrlResumeBtn, logLbl, ctrlLogBox
        });
    }

    void SetWindowSize(int dpWidth, int dpHeight)
    {
        int targetW = Dp(dpWidth);
        int targetH = Dp(dpHeight);
        if (ClientSize.Width != targetW || ClientSize.Height != targetH)
        {
            int diffW = targetW - ClientSize.Width;
            int diffH = targetH - ClientSize.Height;
            ClientSize = new Size(targetW, targetH);
            int btnW = Dp(42);
            titleBar.Width = targetW - 2;
            closeBtn.Left = titleBar.Width - btnW;
            minBtn.Left = titleBar.Width - btnW * 2;
            if (Visible && Left > -10000)
            {
                Left = Math.Max(20, Left - diffW / 2);
                Top = Math.Max(20, Top - diffH / 2);
            }
            Invalidate();
        }
        titleBar.Invalidate();
    }

    void ShowInputView()
    {
        if (controlTimer != null) controlTimer.Stop();
        controlViewActive = false;
        Text = "校园跑助手 安装程序";
        deployPanel.Visible = false;
        controlPanel.Visible = false;
        inputPanel.Visible = true;
        SetWindowSize(580, 390);
    }

    void ShowDeployView()
    {
        if (controlTimer != null) controlTimer.Stop();
        controlViewActive = false;
        Text = "校园跑助手 安装程序";
        inputPanel.Visible = false;
        controlPanel.Visible = false;
        deployPanel.Visible = true;
        SetWindowSize(580, 496);
    }

    void ShowControlPanelView(bool previewSample)
    {
        controlViewActive = true;
        Text = "校园跑";
        inputPanel.Visible = false;
        deployPanel.Visible = false;
        controlPanel.Visible = true;
        SetWindowSize(460, 380);

        controlLines.Clear();
        seenBackendLogs.Clear();
        if (previewSample)
        {
            schoolDropdown.Text = "请选择学校";
            schoolDropdown.HasSelection = false;
            ctrlStartBtn.Enabled = true;
            ctrlPauseBtn.Enabled = true;
            ctrlResumeBtn.Enabled = true;
            controlLines.Add("[21:30:02] 程序已就绪");
            controlLines.Add("[21:30:10] 已加载学校列表");
            controlLines.Add("[21:30:15] 等待开始运行...");
            ctrlLogBox.LogText = string.Join("\r\n", controlLines);
        }
        else
        {
            LoadFallbackCampuses();
            AppendControlLog("程序已就绪");
            AppendControlLog("已加载学校列表");
            AppendControlLog("等待开始运行...");
        }
    }

    void LoadFallbackCampuses()
    {
        campusOptions.Clear();
        campusOptions.Add(new CampusOption { Id = "shgs-jiading", Name = "上海工商职业技术学院 · 嘉定校区", Ready = true });
        campusOptions.Add(new CampusOption { Id = "shmcvc-north", Name = "上海现代化工职业学院 · 北校区", Ready = true });
    }

    void AppendControlLog(string msg)
    {
        if (string.IsNullOrWhiteSpace(msg)) return;
        string clean = msg.Trim();
        string formatted = clean;
        if (!(clean.Length >= 10 && clean[0] == '[' && clean[9] == ']'))
        {
            if (clean.Length >= 9 && clean[2] == ':' && clean[5] == ':' && clean[8] == ' ')
            {
                formatted = "[" + clean.Substring(0, 8) + "] " + clean.Substring(9);
            }
            else
            {
                formatted = "[" + DateTime.Now.ToString("HH:mm:ss") + "] " + clean;
            }
        }
        controlLines.Add(formatted);
        if (controlLines.Count > 120) controlLines.RemoveRange(0, controlLines.Count - 120);
        ctrlLogBox.LogText = string.Join("\r\n", controlLines);
    }

    void OpenSchoolMenu()
    {
        schoolMenu.Items.Clear();
        foreach (CampusOption item in campusOptions)
        {
            CampusOption captured = item;
            string label = captured.Ready ? captured.Name : (captured.Name + "（待校准）");
            ToolStripMenuItem mi = new ToolStripMenuItem(label);
            mi.Checked = string.Equals(captured.Id, selectedCampusId, StringComparison.Ordinal);
            mi.Width = schoolDropdown.Width;
            mi.Click += async (s, e) => await SelectCampusAsync(captured);
            schoolMenu.Items.Add(mi);
        }
        if (schoolMenu.Items.Count > 0)
        {
            schoolDropdown.DropdownOpen = true;
            schoolMenu.Show(schoolDropdown, new Point(0, schoolDropdown.Height + Dp(2)));
        }
    }

    string ResolveToken()
    {
        string baseDir = string.IsNullOrWhiteSpace(activeBaseRoot) ? baseBox.Text.Trim() : activeBaseRoot;
        string connFile = Path.Combine(baseDir, "Runner", "data", "connection.json");
        if (!File.Exists(connFile)) return "";
        try
        {
            var js = new JavaScriptSerializer();
            var obj = js.DeserializeObject(File.ReadAllText(connFile, Encoding.UTF8)) as Dictionary<string, object>;
            if (obj != null && obj.ContainsKey("token") && obj["token"] != null)
            {
                return obj["token"].ToString();
            }
        }
        catch { }
        return "";
    }

    bool IsBridgeHealthy()
    {
        try
        {
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:38261/health");
            req.Method = "GET";
            req.Timeout = 1000;
            using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
            {
                using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                {
                    var result = new JavaScriptSerializer().DeserializeObject(sr.ReadToEnd()) as Dictionary<string, object>;
                    return resp.StatusCode == HttpStatusCode.OK && result != null
                        && result.ContainsKey("app") && Convert.ToString(result["app"]) == "xbud-local-bridge"
                        && result.ContainsKey("version") && Convert.ToString(result["version"]) == Program.AppVersion;
                }
            }
        }
        catch
        {
            return false;
        }
    }

    void EnsureBridgeStarted()
    {
        if (bridgeStarting || IsBridgeHealthy()) return;
        string baseDir = string.IsNullOrWhiteSpace(activeBaseRoot) ? baseBox.Text.Trim() : activeBaseRoot;
        string installRoot = Path.Combine(baseDir, "Runner", Program.AppVersion);
        string dataDir = Path.Combine(baseDir, "Runner", "data");
        string pythonw = Path.Combine(installRoot, "runtime", "pythonw.exe");
        string appDir = Path.Combine(installRoot, "app");
        string mumuRoot = string.IsNullOrWhiteSpace(activeMumuRoot) ? SetupEnv.DetectMuMuRoot(baseDir) : activeMumuRoot;
        if (!File.Exists(pythonw) || !Directory.Exists(appDir)) return;

        bridgeStarting = true;
        try
        {
            ProcessStartInfo psi = new ProcessStartInfo(
                pythonw,
                "-B -m bootstrap --start --root \"" + baseDir + "\" --data \"" + dataDir + "\" --mumu \"" + mumuRoot + "\" --port 38261"
            );
            psi.WorkingDirectory = appDir;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.WindowStyle = ProcessWindowStyle.Hidden;
            Process.Start(psi);
        }
        catch { }
        finally { bridgeStarting = false; }
    }

    Dictionary<string, object> BridgeRequest(string method, string path, string bodyJson)
    {
        string token = ResolveToken();
        if (string.IsNullOrEmpty(token)) throw new Exception("未找到连接凭据，请先完成部署。");
        HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:38261" + path);
        req.Method = method;
        req.Timeout = 4000;
        req.Headers["X-Xbud-Token"] = token;
        if (method == "POST")
        {
            byte[] bytes = Encoding.UTF8.GetBytes(string.IsNullOrEmpty(bodyJson) ? "{}" : bodyJson);
            req.ContentType = "application/json; charset=utf-8";
            req.ContentLength = bytes.Length;
            using (Stream s = req.GetRequestStream())
            {
                s.Write(bytes, 0, bytes.Length);
            }
        }
        try
        {
            using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
            using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
            {
                var js = new JavaScriptSerializer();
                return js.DeserializeObject(sr.ReadToEnd()) as Dictionary<string, object>;
            }
        }
        catch (WebException wex)
        {
            if (wex.Response != null)
            {
                using (StreamReader sr = new StreamReader(wex.Response.GetResponseStream(), Encoding.UTF8))
                {
                    string errRaw = sr.ReadToEnd();
                    string errMsg = "";
                    try
                    {
                        var js = new JavaScriptSerializer();
                        var errObj = js.DeserializeObject(errRaw) as Dictionary<string, object>;
                        if (errObj != null && errObj.ContainsKey("error") && errObj["error"] != null)
                        {
                            errMsg = errObj["error"].ToString();
                        }
                    }
                    catch { }
                    throw new Exception(string.IsNullOrEmpty(errMsg) ? errRaw : errMsg);
                }
            }
            throw;
        }
    }

    void StartControlPolling()
    {
        if (controlTimer == null)
        {
            controlTimer = new Timer();
            controlTimer.Interval = 1500;
            controlTimer.Tick += async (s, e) => await PollControlStateAsync();
        }
        controlTimer.Start();
        Task ignored = PollControlStateAsync();
    }

    async Task PollControlStateAsync()
    {
        if (!controlViewActive || pollingControl) return;
        pollingControl = true;
        try
        {
            Dictionary<string, object> state = await Task.Run(() =>
            {
                if (!IsBridgeHealthy())
                {
                    EnsureBridgeStarted();
                    System.Threading.Thread.Sleep(500);
                }
                return BridgeRequest("GET", "/state", null);
            });
            ApplyControlSnapshot(state);
        }
        catch { }
        finally { pollingControl = false; }
    }

    void ApplyControlSnapshot(Dictionary<string, object> state)
    {
        if (state == null || !controlViewActive) return;

        if (state.ContainsKey("campuses") && state["campuses"] is object[])
        {
            object[] rawList = (object[])state["campuses"];
            campusOptions.Clear();
            foreach (object obj in rawList)
            {
                var item = obj as Dictionary<string, object>;
                if (item == null) continue;
                campusOptions.Add(new CampusOption
                {
                    Id = item.ContainsKey("id") && item["id"] != null ? item["id"].ToString() : "",
                    Name = item.ContainsKey("name") && item["name"] != null ? item["name"].ToString() : "",
                    Ready = item.ContainsKey("ready") && item["ready"] is bool ? (bool)item["ready"] : true
                });
            }
        }

        string cid = state.ContainsKey("campus_id") && state["campus_id"] != null ? state["campus_id"].ToString() : "";
        string cname = state.ContainsKey("school") && state["school"] != null ? state["school"].ToString() : "";
        if (!string.IsNullOrEmpty(cid))
        {
            selectedCampusId = cid;
            if (!string.IsNullOrEmpty(cname))
            {
                schoolDropdown.Text = cname;
                schoolDropdown.HasSelection = true;
            }
        }

        lastBackendPhase = state.ContainsKey("phase") && state["phase"] != null ? state["phase"].ToString() : "idle";
        bool activeRun = lastBackendPhase == "checking" || lastBackendPhase == "preparing" || lastBackendPhase == "running" || lastBackendPhase == "finishing";
        bool readyProfile = !(state.ContainsKey("profile_ready") && state["profile_ready"] is bool) || (bool)state["profile_ready"];
        bool canResume = state.ContainsKey("can_resume") && state["can_resume"] is bool && (bool)state["can_resume"];

        ctrlStartBtn.Enabled = !activeRun && readyProfile;
        ctrlPauseBtn.Enabled = activeRun;
        ctrlResumeBtn.Enabled = !activeRun && readyProfile && canResume;

        if (state.ContainsKey("logs") && state["logs"] is object[])
        {
            object[] logs = (object[])state["logs"];
            foreach (object entry in logs)
            {
                string line = entry != null ? entry.ToString() : "";
                if (!string.IsNullOrEmpty(line) && !seenBackendLogs.Contains(line))
                {
                    seenBackendLogs.Add(line);
                    AppendControlLog(line);
                }
            }
        }
    }

    async Task SelectCampusAsync(CampusOption option)
    {
        if (option == null) return;
        try
        {
            var js = new JavaScriptSerializer();
            string payload = js.Serialize(new Dictionary<string, object> { { "campus_id", option.Id } });
            Dictionary<string, object> state = await Task.Run(() => BridgeRequest("POST", "/campus", payload));
            selectedCampusId = option.Id;
            schoolDropdown.Text = option.Name;
            schoolDropdown.HasSelection = true;
            AppendControlLog("已切换学校：" + option.Name);
            ApplyControlSnapshot(state);
        }
        catch (Exception ex)
        {
            AppendControlLog("切换学校失败：" + ex.Message);
        }
    }

    async Task TriggerStartAsync()
    {
        try
        {
            string body = (lastBackendPhase == "completed" || lastBackendPhase == "needs_review")
                ? "{\"new_attempt\":true,\"automatic\":false}"
                : "{\"force\":false,\"automatic\":false}";
            Dictionary<string, object> res = await Task.Run(() => BridgeRequest("POST", "/start", body));
            if (res != null && res.ContainsKey("started") && res["started"] is bool && (bool)res["started"])
            {
                AppendControlLog("已发送开始任务指令");
            }
            else
            {
                string reason = res != null && res.ContainsKey("reason") && res["reason"] != null ? res["reason"].ToString() : "无法开始";
                if (reason == "existing_record_needs_review") reason = "所选小步点有未核对的旧记录，请先打开对应版本查看运动记录。";
                AppendControlLog("未能开始：" + reason);
            }
            await PollControlStateAsync();
        }
        catch (Exception ex)
        {
            AppendControlLog("开始失败：" + ex.Message);
        }
    }

    async Task TriggerStopAsync()
    {
        try
        {
            await Task.Run(() => BridgeRequest("POST", "/stop", "{}"));
            AppendControlLog("已发送暂停任务指令");
            await PollControlStateAsync();
        }
        catch (Exception ex)
        {
            AppendControlLog("暂停失败：" + ex.Message);
        }
    }

    async Task TriggerResumeAsync()
    {
        try
        {
            Dictionary<string, object> res = await Task.Run(() => BridgeRequest("POST", "/resume", "{}"));
            if (res != null && res.ContainsKey("started") && res["started"] is bool && (bool)res["started"])
            {
                AppendControlLog("已发送继续任务指令");
            }
            else
            {
                string reason = res != null && res.ContainsKey("reason") && res["reason"] != null ? res["reason"].ToString() : "当前无可恢复记录";
                AppendControlLog("未能继续：" + reason);
            }
            await PollControlStateAsync();
        }
        catch (Exception ex)
        {
            AppendControlLog("继续失败：" + ex.Message);
        }
    }

    void PickFolder(FramedTextBox target, string description)
    {
        using (var dlg = new FolderBrowserDialog())
        {
            dlg.Description = description;
            if (Directory.Exists(target.Text)) dlg.SelectedPath = target.Text;
            if (dlg.ShowDialog(this) == DialogResult.OK)
            {
                target.Text = dlg.SelectedPath;
            }
        }
    }

    void ApplyStageUpdate(int stage, string status, string detail, int pct)
    {
        if (InvokeRequired)
        {
            BeginInvoke((Action)(() => ApplyStageUpdate(stage, status, detail, pct)));
            return;
        }
        StageState st = StageState.Running;
        if (string.Equals(status, "done", StringComparison.OrdinalIgnoreCase)) st = StageState.Done;
        else if (string.Equals(status, "failed", StringComparison.OrdinalIgnoreCase)) st = StageState.Failed;
        else if (string.Equals(status, "pending", StringComparison.OrdinalIgnoreCase)) st = StageState.Pending;

        checklist.SetStage(stage, st, detail);
        deployProgress.Value = pct;
        deployPctLabel.ForeColor = BlueAccent;
        deployPctLabel.Text = Math.Max(0, Math.Min(100, pct)) + "%";
        int done = checklist.DoneCount();
        deployTitle.ForeColor = Color.FromArgb(24, 25, 28);
        deployTitle.Text = "正在部署运行环境 (" + done + " / 5)";
        deploySub.ForeColor = Color.FromArgb(117, 120, 123);
        deploySub.Text = detail;
    }

    void SetFinishButtonAsRunning()
    {
        deploySucceeded = false;
        int rightEdge = deployPanel.Width - Dp(23);
        finishBtn.NormalBackColor = Color.White;
        finishBtn.HoverBackColor = Color.FromArgb(242, 244, 247);
        finishBtn.PressedBackColor = Color.FromArgb(232, 235, 240);
        finishBtn.HasBorder = true;
        finishBtn.ForeColor = Color.FromArgb(48, 49, 51);
        finishBtn.Width = Dp(104);
        finishBtn.Left = rightEdge - finishBtn.Width;
        finishBtn.Text = "正在部署…";
        finishBtn.Enabled = false;
    }

    void SetFinishButtonAsCompleted()
    {
        deploySucceeded = true;
        int rightEdge = deployPanel.Width - Dp(23);
        finishBtn.NormalBackColor = BlueAccent;
        finishBtn.HoverBackColor = BlueHover;
        finishBtn.PressedBackColor = BluePressed;
        finishBtn.HasBorder = false;
        finishBtn.ForeColor = Color.White;
        finishBtn.Width = Dp(116);
        finishBtn.Left = rightEdge - finishBtn.Width;
        finishBtn.Text = "进入控制台";
        finishBtn.Enabled = true;
    }

    void SetFinishButtonAsFailed()
    {
        deploySucceeded = false;
        int rightEdge = deployPanel.Width - Dp(23);
        int gap = Dp(10);
        finishBtn.NormalBackColor = Color.White;
        finishBtn.HoverBackColor = Color.FromArgb(242, 244, 247);
        finishBtn.PressedBackColor = Color.FromArgb(232, 235, 240);
        finishBtn.HasBorder = true;
        finishBtn.ForeColor = Color.FromArgb(48, 49, 51);
        finishBtn.Width = Dp(96);
        finishBtn.Left = rightEdge - finishBtn.Width;
        finishBtn.Text = "关闭";
        finishBtn.Enabled = true;

        retryBtn.Left = finishBtn.Left - gap - retryBtn.Width;
        retryBtn.Visible = true;
    }

    async Task StartInstallAsync()
    {
        string baseRoot = baseBox.Text.Trim();
        string mumuRoot = mumuBox.Text.Trim();

        if (string.IsNullOrEmpty(baseRoot))
        {
            MessageBox.Show(this, "请选择程序安装目录。", "提示", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        if (!SetupEnv.IsValidMuMuRoot(mumuRoot))
        {
            MessageBox.Show(
                this,
                "未在所选 MuMu 目录下找到 nx_main\\mumu-cli.exe。\r\n请点击“选择”指定正确的 MuMu 12 安装目录。",
                "MuMu 路径无效",
                MessageBoxButtons.OK,
                MessageBoxIcon.Warning
            );
            return;
        }

        installing = true;
        closeBtn.Enabled = false;
        checklist.Reset();
        deployProgress.Value = 0;
        deployPctLabel.ForeColor = BlueAccent;
        deployPctLabel.Text = "0%";
        deployTitle.ForeColor = Color.FromArgb(24, 25, 28);
        deployTitle.Text = "正在部署运行环境 (0 / 5)";
        deploySub.ForeColor = Color.FromArgb(117, 120, 123);
        deploySub.Text = "请勿关闭窗口，完成一类任务后会自动打勾。";
        retryBtn.Visible = false;
        SetFinishButtonAsRunning();
        ShowDeployView();

        try
        {
            await Task.Run(() => Program.Install(baseRoot, mumuRoot, ApplyStageUpdate));
            deployProgress.Value = 100;
            deployPctLabel.ForeColor = Color.FromArgb(24, 160, 88);
            deployPctLabel.Text = "100%";
            deployTitle.ForeColor = Color.FromArgb(24, 25, 28);
            deployTitle.Text = "全部部署完成 (5 / 5)";
            deploySub.ForeColor = Color.FromArgb(117, 120, 123);
            deploySub.Text = "校园跑助手已安装到 MuMu，可直接进入控制台使用。";
            SetFinishButtonAsCompleted();
        }
        catch (Exception ex)
        {
            checklist.MarkActiveAsFailed(ex.Message);
            deployTitle.ForeColor = Color.FromArgb(217, 45, 32);
            deployTitle.Text = "部署未完成";
            deployPctLabel.ForeColor = Color.FromArgb(217, 45, 32);
            deploySub.ForeColor = Color.FromArgb(217, 45, 32);
            deploySub.Text = ex.Message;
            SetFinishButtonAsFailed();
        }
        finally
        {
            installing = false;
            closeBtn.Enabled = true;
        }
    }

    public void RenderPreviews(string outDir)
    {
        Directory.CreateDirectory(outDir);
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        Location = new Point(-32000, -32000);
        Show();
        Application.DoEvents();

        Action<string> capture = name =>
        {
            Application.DoEvents();
            using (Bitmap bmp = new Bitmap(Width, Height))
            {
                DrawToBitmap(bmp, new Rectangle(0, 0, Width, Height));
                bmp.Save(Path.Combine(outDir, name), ImageFormat.Png);
            }
        };

        ShowInputView();
        capture("1-setup-input.png");

        ShowDeployView();
        checklist.Reset();
        checklist.SetStage(1, StageState.Done, "安装目录与模拟器路径核验通过");
        checklist.SetStage(2, StageState.Done, "便携运行库与完整 Python 源码已释放");
        checklist.SetStage(3, StageState.Running, "正在检查 Windows 简体中文识别组件…");
        deployProgress.Value = 66;
        deployPctLabel.ForeColor = BlueAccent;
        deployPctLabel.Text = "66%";
        deployTitle.ForeColor = Color.FromArgb(24, 25, 28);
        deployTitle.Text = "正在部署运行环境 (2 / 5)";
        deploySub.ForeColor = Color.FromArgb(117, 120, 123);
        deploySub.Text = "正在检查 Windows 简体中文识别组件…";
        retryBtn.Visible = false;
        SetFinishButtonAsRunning();
        capture("2-deploy-running.png");

        checklist.SetStage(3, StageState.Done, "MuMu 已连接 · 中文识别环境正常");
        checklist.SetStage(4, StageState.Done, "本机后台服务与端口映射已就绪");
        checklist.SetStage(5, StageState.Done, "安卓组件已就绪，已在模拟器内打开校园跑助手");
        deployProgress.Value = 100;
        deployPctLabel.ForeColor = Color.FromArgb(24, 160, 88);
        deployPctLabel.Text = "100%";
        deployTitle.ForeColor = Color.FromArgb(24, 25, 28);
        deployTitle.Text = "全部部署完成 (5 / 5)";
        deploySub.ForeColor = Color.FromArgb(117, 120, 123);
        deploySub.Text = "校园跑助手已安装到 MuMu，可直接进入控制台使用。";
        SetFinishButtonAsCompleted();
        capture("3-deploy-completed.png");

        ShowControlPanelView(true);
        capture("4-control-panel.png");
    }
}

class Program
{
    public const string AppVersion = "1.3.19";

    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();

    static bool Same(ZipArchiveEntry item, string path)
    {
        if (!File.Exists(path) || new FileInfo(path).Length != item.Length) return false;
        using (var hash = System.Security.Cryptography.SHA256.Create())
        using (var a = item.Open())
        using (var b = File.OpenRead(path))
        {
            return Convert.ToBase64String(hash.ComputeHash(a)) == Convert.ToBase64String(hash.ComputeHash(b));
        }
    }

    static string GetArg(string[] args, string name)
    {
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (string.Equals(args[i], name, StringComparison.OrdinalIgnoreCase)) return args[i + 1];
        }
        return "";
    }

    [STAThread]
    static int Main(string[] args)
    {
        try { SetProcessDPIAware(); } catch { }

        string previewDir = GetArg(args, "--preview-ui");
        if (!string.IsNullOrWhiteSpace(previewDir))
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (SetupForm f = new SetupForm(true, true))
            {
                f.RenderPreviews(previewDir);
            }
            return 0;
        }

        bool forceSetup = Array.IndexOf(args, "--setup") >= 0;

        string baseRoot = GetArg(args, "--root");
        if (string.IsNullOrWhiteSpace(baseRoot)) baseRoot = SetupEnv.SelectDefaultBaseRoot();
        string tempDir = Path.Combine(baseRoot, "temp");
        try
        {
            Directory.CreateDirectory(tempDir);
            Environment.SetEnvironmentVariable("TEMP", tempDir);
            Environment.SetEnvironmentVariable("TMP", tempDir);

            if (Array.IndexOf(args, "--quiet") >= 0)
            {
                string mumuRoot = GetArg(args, "--mumu");
                if (string.IsNullOrWhiteSpace(mumuRoot)) mumuRoot = SetupEnv.DetectMuMuRoot(baseRoot);
                Install(baseRoot, mumuRoot, null);
                return 0;
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm(forceSetup, false));
            return 0;
        }
        catch (Exception e)
        {
            try
            {
                Directory.CreateDirectory(tempDir);
                File.WriteAllText(Path.Combine(tempDir, "runner-setup-error.txt"), e.ToString(), Encoding.UTF8);
            }
            catch { }
            return 1;
        }
    }

    public static void Install(string baseRoot, string mumuRoot, Action<int, string, string, int> report)
    {
        Action<int, string, string, int> emit = (stage, status, detail, pct) =>
        {
            if (report != null) report(stage, status, detail, pct);
        };

        emit(1, "running", "正在核验安装目录与模拟器路径…", 5);
        baseRoot = Path.GetFullPath(baseRoot);
        string driveRoot = Path.GetPathRoot(baseRoot);
        if (string.IsNullOrEmpty(driveRoot) || !Directory.Exists(driveRoot))
        {
            throw new Exception("目标磁盘不可用：" + baseRoot);
        }
        if (!SetupEnv.IsValidMuMuRoot(mumuRoot))
        {
            throw new Exception("未找到有效的 MuMu 模拟器目录（需要包含 nx_main\\mumu-cli.exe）：" + mumuRoot);
        }

        string installRoot = Path.Combine(baseRoot, "Runner", AppVersion);
        string dataDir = Path.Combine(baseRoot, "Runner", "data");
        string tempDir = Path.Combine(baseRoot, "temp");
        Directory.CreateDirectory(dataDir);
        Directory.CreateDirectory(tempDir);

        string cfgJson = "{\n"
                       + "  \"root\": \"" + SetupEnv.JsonEscape(baseRoot) + "\",\n"
                       + "  \"mumu_root\": \"" + SetupEnv.JsonEscape(mumuRoot) + "\",\n"
                       + "  \"version\": \"" + AppVersion + "\"\n"
                       + "}\n";
        File.WriteAllText(Path.Combine(dataDir, "config.json"), cfgJson, Encoding.UTF8);
        emit(1, "done", "安装目录与模拟器路径核验通过", 15);

        emit(2, "running", "正在准备释放运行环境与完整 Python 源码…", 16);
        Directory.CreateDirectory(installRoot);
        string prefix = Path.GetFullPath(installRoot) + Path.DirectorySeparatorChar;
        using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
        using (ZipArchive zip = new ZipArchive(stream, ZipArchiveMode.Read))
        {
            int total = Math.Max(1, zip.Entries.Count);
            int current = 0;
            int lastReportedPct = -1;
            foreach (ZipArchiveEntry item in zip.Entries)
            {
                current++;
                string dest = Path.GetFullPath(Path.Combine(installRoot, item.FullName));
                if (!dest.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                {
                    throw new Exception("安装包路径异常。");
                }
                if (string.IsNullOrEmpty(item.Name))
                {
                    Directory.CreateDirectory(dest);
                }
                else if (!Same(item, dest))
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    using (Stream from = item.Open())
                    using (FileStream to = new FileStream(dest, FileMode.Create, FileAccess.Write, FileShare.None))
                    {
                        from.CopyTo(to);
                    }
                }
                int extractPct = (current * 100) / total;
                if (extractPct != lastReportedPct && (extractPct % 5 == 0 || current == total))
                {
                    lastReportedPct = extractPct;
                    emit(2, "running", "正在释放运行环境与完整 Python 源码 (" + extractPct + "%)…", 15 + (extractPct * 30) / 100);
                }
            }
        }
        emit(2, "done", "便携运行库与完整 Python 源码已释放", 45);

        Environment.SetEnvironmentVariable("TEMP", tempDir);
        Environment.SetEnvironmentVariable("TMP", tempDir);

        emit(3, "running", "正在检查运行库并连接 MuMu 模拟器…", 48);
        ProcessStartInfo start = new ProcessStartInfo(
            Path.Combine(installRoot, "runtime", "python.exe"),
            "-B -m bootstrap --install --root \"" + baseRoot + "\" --data \"" + dataDir + "\" --mumu \"" + mumuRoot + "\""
        );
        start.WorkingDirectory = Path.Combine(installRoot, "app");
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.WindowStyle = ProcessWindowStyle.Hidden;
        start.RedirectStandardOutput = true;
        start.RedirectStandardError = true;
        start.StandardOutputEncoding = Encoding.UTF8;
        start.StandardErrorEncoding = Encoding.UTF8;
        start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

        StringBuilder fullLog = new StringBuilder();
        using (Process p = Process.Start(start))
        {
            Task<string> errTask = p.StandardError.ReadToEndAsync();
            string line;
            while ((line = p.StandardOutput.ReadLine()) != null)
            {
                fullLog.AppendLine(line);
                if (line.StartsWith("@@STAGE|", StringComparison.Ordinal))
                {
                    string[] parts = line.Split(new[] { '|' }, 5);
                    int stageIdx, pct;
                    if (parts.Length == 5 && int.TryParse(parts[1], out stageIdx) && int.TryParse(parts[4], out pct))
                    {
                        emit(stageIdx, parts[2], parts[3], pct);
                    }
                }
            }
            p.WaitForExit();
            string errText = errTask.Result;
            if (!string.IsNullOrEmpty(errText)) fullLog.Append(errText);
            File.WriteAllText(Path.Combine(tempDir, "runner-setup.log"), fullLog.ToString(), Encoding.UTF8);
            if (p.ExitCode != 0)
            {
                throw new Exception(errText.Length > 0 ? errText.Trim() : fullLog.ToString().Trim());
            }
        }
        SetupEnv.RecordSuccessfulInstallation(baseRoot, AppVersion);
        List<string> removed = SetupEnv.CleanupOldVersions(baseRoot, AppVersion, Assembly.GetExecutingAssembly().Location);
        if (removed.Count > 0)
        {
            int totalRemoved = SetupEnv.CountReportedOldVersions(baseRoot) + removed.Count;
            try
            {
                StringBuilder cleanLog = new StringBuilder();
                cleanLog.AppendLine("已自动清理旧版文件：");
                foreach (string item in removed)
                {
                    cleanLog.AppendLine("  - " + item);
                }
                File.AppendAllText(Path.Combine(tempDir, "runner-setup.log"), cleanLog.ToString(), Encoding.UTF8);
            }
            catch { }
            emit(5, "done", "安卓组件已就绪，已在模拟器内打开校园跑助手（已清理旧版 " + totalRemoved + " 项）", 100);
        }
    }
}
