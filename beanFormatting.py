from PySide2.QtCore import Qt, Signal, Slot
import PySide2.QtWidgets as QtW
import clipboard


# Table Styling
class DelegateAlignRight(QtW.QStyledItemDelegate):
    """
    Used for styling QTableViews
    This will set cell text alignment to Right
    """
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.displayAlignment = (Qt.AlignRight | Qt.AlignVCenter)


class BeanTableNameItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle job or node names.
    We'll set this up in case we need it later.
    """
    def __init__(self, value, alt=None):
        super().__init__(value)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        self.setToolTip("Click to copy the Pulze Job ID")

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value
        self.alt_value = alt

    def clicked(self):
        if self.alt_value is not None:
            clipboard.copy(self.alt_value)


class BeanTableDateItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting dates correctly.
    We can actually leave this as an alphanumeric sort so long as we use YYYY-MM-DD-HH-MM format,
    But we'll set this up in case we need it later.
    """
    def __init__(self, value):
        super().__init__(value)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value


class BeanTableFrameItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting Frame Counts correctly.
    Simply converts the values to int before comparing.
    """
    def __init__(self, value):
        super().__init__(value)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value

    # Custom less-than comparison to make sure this gets turned back into a number
    def __lt__(self, other):
        if isinstance(other, BeanTableFrameItem):
            # Ideally compare it this way
            return int(self.value) < int(other.value)
        else:
            # Fallback to the default method
            return super(QtW.QTableWidgetItem, self).__lt__(other)


class BeanTableFrameTimeItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting Avg Frame Times correctly.
    Drops any non-numeric chars and then performs a float comparison.
    """
    def __init__(self, value):
        super().__init__(value)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value

    # Custom less-than comparison to make sure this gets turned back into a number
    def __lt__(self, other):
        if isinstance(other, BeanTableFrameTimeItem):
            # Ideally compare it this way
            # Run through the two strings, only keeping numeric and . chars
            approved = "0123456789."
            this_value = ""
            that_value = ""

            for char in self.value:
                this_value += char if char in approved else ""
            for char in other.value:
                that_value += char if char in approved else ""

            return float(this_value) < float(that_value)

        else:
            # Fallback to the default method
            return super(QtW.QTableWidgetItem, self).__lt__(other)


class BeanTableCostItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting dollar amounts correctly.
    Unimplemented, but we'll set this up in case we need it later.
    """
    def __init__(self, value):
        super().__init__(value)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value
