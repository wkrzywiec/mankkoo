import styles from "./Table.module.css";

import { getColor } from "@/app/colors";
import { currencyFormat } from "@/utils/Formatter";
import EmptyState from "@/components/elements/EmptyState";

const COLOR_CIRCLE_CELL_PATTERN = "circle_#"

export interface TableData {
    data: string [][];
    hasHeader: boolean;
    boldLastRow: boolean;
    currencyColumnIdx: number;
    colorsColumnIdx: number;
}

export default function Table({
    data=[],
    onRowClick=()=>{ console.debug('click')},
    rowIds=[],
    hasHeader=false,
    hasRowNumber=true,
    boldLastRow=false,
    boldRowIndices=[],
    currencyColumnIdx=-1,
    colorsColumnIdx=-1,
    rowActionLabel,
    onRowAction,
    style={}
}: {
    data?: string [][];
    onRowClick?: (id:string) => void,
    rowIds?: string[];
    hasHeader?: boolean;
    hasRowNumber?: boolean;
    boldLastRow?: boolean;
    boldRowIndices?: number[];
    currencyColumnIdx?: number;
    colorsColumnIdx?: number;
    rowActionLabel?: string;
    onRowAction?: (id: string) => void;
    style?: React.CSSProperties;
    }) {

    const headerRowsCount = hasHeader ? 1 : 0
    if (data.length <= headerRowsCount) return <EmptyState />

    // rows are copied, as the columns added below must not pile up in the caller's data on every render
    const preparedData: string [][] = data.map(row => [...row])

    addRowNumberColumn(preparedData, hasRowNumber, hasHeader, boldLastRow)
    addColorCircleColumn(preparedData, colorsColumnIdx, hasHeader, boldLastRow)

    const rows = preparedData.map((rowData, rowIndex) => 
        <tr key={rowIndex} className={(defineRowClass(preparedData, rowIndex, boldLastRow, boldRowIndices, hasHeader))} onClick={() => onRowClick(rowIds[rowIndex-1])}>
            { rowData.map((cellData, cellIndex) => {
                
                if (shouldAddColorCircleToCell(preparedData, rowIndex, boldLastRow, cellData)) {
                    return <td key={rowIndex + "_" + cellIndex}><span className={styles.dot} style={{backgroundColor: cellData.replace(COLOR_CIRCLE_CELL_PATTERN, "")}}></span></td>
                }

                if (shouldSkipAddColorCircleToCellAndLeaveItEmpty(cellData, preparedData, rowIndex, boldLastRow)) {
                    return <td key={rowIndex + "_" + cellIndex}></td>
                }

                return <td key={rowIndex + "_" + cellIndex}>{cellIndex === currencyColumnIdx ? currencyFormat(cellData) : String(cellData)}</td>
            }
                
            )}
            { onRowAction && (
                <td key={rowIndex + "_action"}>
                    { rowIndex >= headerRowsCount && (
                        <button className={styles.rowAction} onClick={(event) => { event.stopPropagation(); onRowAction(rowIds[rowIndex - headerRowsCount]) }}>
                            {rowActionLabel}
                        </button>
                    )}
                </td>
            )}
        </tr>
    )
    return (
        <table className={styles.table} style={style}>
            <tbody>
                {rows}
            </tbody>
        </table>
    )
}

function addColorCircleColumn(data: string[][], colorsColumnIdx: number, skipFirstRow: boolean, skipLastRow: boolean): void {
    if (colorsColumnIdx === -1) return
    
    const colorCircleIsAlreadyPresent = data[0].some(cell => String(cell ?? "").includes(COLOR_CIRCLE_CELL_PATTERN))
    
    if (!colorCircleIsAlreadyPresent) {
        data.forEach((row, rowIndex) => {
            if ((skipLastRow && rowIndex === data.length - 1) || (skipFirstRow && rowIndex === 0)) {
                row.splice(colorsColumnIdx, 0, '')
            } else {
                row.splice(colorsColumnIdx, 0, COLOR_CIRCLE_CELL_PATTERN + getColor(rowIndex))
            }
        })
    }
}

function addRowNumberColumn(data: string[][], hasRowNumber: boolean, skipFirstRow: boolean, skipLastRow: boolean): void {
    if (hasRowNumber === false) return

    const rowNumberColumnIsNotPresent = skipFirstRow ? data[1][0] != '01' : data[0][0] != '01'
    
    if (rowNumberColumnIsNotPresent) {
        data.forEach((row, rowIndex) => {
            if ((skipLastRow && rowIndex === data.length - 1) || (skipFirstRow && rowIndex === 0)) {
                row.splice(0, 0, '')
            } else {
                row.splice(0, 0, skipFirstRow ? rowNumberAsString(rowIndex) : rowNumberAsString(rowIndex + 1));
            }
        })
    }
}

function rowNumberAsString(rowIndex: number): string {
    const rowIndexStr = rowIndex.toString()
    return rowIndexStr.length === 1 ? '0' + rowIndexStr : rowIndexStr
}



function defineRowClass(data: string[][], rowIndex: number, boldLastRow: boolean, boldRowIndices: number[], hasHeader: boolean) {
    if (shouldBoldLastRow(data, rowIndex, boldLastRow)) {
        return styles.boldedRow;
    }
    
    if (boldRowIndices.includes(rowIndex)) {
        return styles.boldedRow;
    }
    
    if (shouldBoldFirstRow(data, rowIndex, hasHeader)) {
        return styles.boldedFirstRow;
    }
    return styles.row;
}

function shouldBoldLastRow(data: string[][], rowIndex: number, boldLastRow: boolean): boolean {
    return boldLastRow && rowIndex + 1 == data.length;
}

function shouldBoldFirstRow(data: string[][], rowIndex: number, hasHeader: boolean): boolean {
    return hasHeader && rowIndex === 0;
}

function shouldAddColorCircleToCell(data: string[][], rowIndex: number, boldLastRow: boolean, cellData?: string) {
    if (typeof cellData !== "string") {
        cellData = String(cellData ?? "")
    }
    return cellData.includes(COLOR_CIRCLE_CELL_PATTERN) && !shouldBoldLastRow(data, rowIndex, boldLastRow)
}

function shouldSkipAddColorCircleToCellAndLeaveItEmpty(cellData: string, data: string[][], rowIndex: number, boldLastRow: boolean) {
    if (typeof cellData !== "string") {
        cellData = String(cellData ?? "")
    }
    return cellData.includes(COLOR_CIRCLE_CELL_PATTERN) && shouldBoldLastRow(data, rowIndex, boldLastRow)
}

