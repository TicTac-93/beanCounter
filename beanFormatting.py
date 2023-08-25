from PySide2.QtCore import Qt, Signal, Slot
import PySide2.QtWidgets as QtW
import clipboard
import time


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
    But we'll still sort using the UNIX timestamps to be safe.
    """
    def __init__(self, value):
        """
        :type value: int
        :param value: UNIX timestamp in seconds
        """
        time_formatted = time.strftime("%Y-%m-%d %H:%M", time.gmtime(value))
        super().__init__(time_formatted)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        # Store the original timestamp in seconds
        self.value = value

    # Custom less-than comparison to make sure we use the seconds integer
    def __lt__(self, other):
        if isinstance(other, BeanTableDateItem):
            # Ideally compare it this way
            return self.value < other.value

        else:
            # Fallback to the default method
            return super(QtW.QTableWidgetItem, self).__lt__(other)


class BeanTableFrameItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting Frame Counts correctly.
    Stores the value as an int, internally.
    """
    def __init__(self, value):
        """
        :type value: int
        :param value: Frame count
        """
        super().__init__(str(value))
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        # Store the value as an int
        self.value = value

    # Custom less-than comparison to make sure we use the ints
    def __lt__(self, other):
        if isinstance(other, BeanTableFrameItem):
            # Ideally compare it this way
            return self.value < other.value
        else:
            # Fallback to the default method
            return super(QtW.QTableWidgetItem, self).__lt__(other)


class BeanTableFrameTimeItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting Avg Frame Times correctly.
    Displays the time as decimal minutes, but saves the original value in seconds for comparison.
    """
    def __init__(self, value):
        """
        :type value: int
        :param value: Frame time, in seconds.
        """
        time_formatted = "%.2f min" % (value / 60)
        super().__init__(time_formatted)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        # Store the frame time in seconds internally
        self.value = value

    # Custom less-than comparison to make sure we use the seconds integer
    def __lt__(self, other):
        if isinstance(other, BeanTableFrameTimeItem):
            # Ideally compare it this way
            return self.value < other.value

        else:
            # Fallback to the default method
            return super(QtW.QTableWidgetItem, self).__lt__(other)


class BeanTableCostItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting dollar amounts correctly.
    Takes a float as input, simply displaying it as dollars and cents.  Stores the float for comparison.
    """
    def __init__(self, value):
        cost_formatted = "$%.2f" % value
        super().__init__(cost_formatted)
        self.setFlags(self.flags() & ~Qt.ItemIsEditable)

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value

    # Custom less-than comparison to make sure we use the original float
    def __lt__(self, other):
        if isinstance(other, BeanTableCostItem):
            # Ideally compare it this way
            return self.value < other.value

        else:
            # Fallback to the default method
            return super(QtW.QTableWidgetItem, self).__lt__(other)
