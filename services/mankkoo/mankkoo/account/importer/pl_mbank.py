import io

import numpy as np
import pandas as pd

import mankkoo.account.models as models
import mankkoo.database as db

# the first column of the table header; everything above it describes the report
HEADER_START = "#Data operacji"


class Mbank(models.Importer):
    # Mbank bank (PL) - https://www.mbank.pl
    def load_file_by_filename(self, file_path: str) -> pd.DataFrame:
        with open(file_path, "rb") as file:
            return self.load_file_by_contents(file.read())

    def load_file_by_contents(self, contents: bytes) -> pd.DataFrame:
        lines = self.__decode(contents).splitlines()
        header = next(
            (i for i, line in enumerate(lines) if line.startswith(HEADER_START)), None
        )
        if header is None:
            raise ValueError(
                f"Not an mBank list of operations: there is no '{HEADER_START}' header"
            )

        # rows end with more separators than the header, so no column can be taken as the index
        return pd.read_csv(
            io.StringIO("\n".join(lines[header:])), sep=";", index_col=False, dtype=str
        )

    def __decode(self, contents: bytes) -> str:
        # UTF-8 or windows-1250; Polish letters written in windows-1250 are not valid UTF-8
        try:
            return contents.decode("utf-8-sig")
        except UnicodeDecodeError:
            return contents.decode("windows-1250")

    def format_file(self, df: pd.DataFrame, account_id: str):
        df = df[["#Data operacji", "#Opis operacji", "#Kwota"]]
        df = df.rename(
            columns={
                "#Data operacji": "Date",
                "#Opis operacji": "Title",
                "#Kwota": "Operation",
            }
        )

        df["Date"] = pd.to_datetime(df.Date, format="%Y-%m-%d").dt.date
        df["Title"] = df["Title"].str.replace(r"\s+", " ", regex=True).str.strip()
        df["Account"] = account_id
        df["Account"] = df["Account"].astype("string")
        df["Currency"] = "PLN"
        df["Details"] = np.NaN
        df["Balance"] = np.NaN

        # an amount looks like "-1 500,00 PLN"
        df["Operation"] = df["Operation"].str.replace(r"PLN|\s", "", regex=True)
        df["Operation"] = df["Operation"].str.replace(",", ".")
        df["Operation"] = pd.to_numeric(df["Operation"])

        result = self.__add_missing_columns(df, ["Category", "Comment"])
        # mBank lists the newest operation first; balances are counted from the oldest
        result = result.iloc[::-1].sort_values(by="Date", kind="stable")
        result.reset_index(drop=True, inplace=True)
        result = result[db.account_columns]
        return result

    def __add_missing_columns(self, df: pd.DataFrame, columns):
        existing_columns = list(df.columns)
        return df.reindex(columns=existing_columns + columns)
