# ------------------------------
#          Stylesheets
# ------------------------------
style_main = """

    QLayout {
        margin: 0px;
    }

    #mainLayout {
        margin: 10px;
    }

    #h1 {
        font: 14px;
    }

    #ReadOnly {
        background: rgba(0,0,0,0);
        border: none;
        color: #111111;
        text-align: left;
    }

    QTabWidget #Page {
    }

    QTabWidget::pane {
        border: 1px solid #CCCCCC;
        background: #EFEFEF;
    }

    QTabWidget::tab-bar {
        bottom: -1px;
    }

    QTabBar::tab {
        border: 1px solid #CCCCCC;
        padding: 3px;
        padding-left: 7px;
        padding-right: 7px;
        margin-left: -1px;

        vertical-align: top;
    }

    QTabBar::tab:first {
        margin-left: 0px;
    }

    QTabBar::tab:selected {
        background: #EFEFEF;
        border-bottom: 0px;
    }

    QTabBar::tab:!selected {
        background: #DDDDDD;
        margin-top: 5px;
    }

    QScrollArea {
        border: 0px;
    }

"""
