"use client";

import styles from "./page.module.css";
import dynamic from "next/dynamic";
import { ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import Indicator from "@/components/elements/Indicator";
import TileHeader from "@/components/elements/TileHeader";
import PieChart, { PieChartData } from "@/components/charts/Piechart";
import TabList from "@/components/elements/TabList";
import { currencyFormat, percentage, profitPercentage, profitPercentageOrDash, walletName } from "@/utils/Formatter";
import { useInvestmentsData } from "./useInvestmentsData";
import { TableData } from "@/components/charts/Table";
import Loader from "@/components/elements/Loader";
import { useWallets } from "./useWallets";
import DiversificationSection from "./DiversificationSection";
import { InvestmentTypesDistributionPerWalletItem, ProfitFigures } from "@/api/InvestmentsPageResponses";
import InvestmentEventModal from "@/components/elements/InvestmentEventModal";
import Button from "@/components/elements/Button";
import EmptyState from "@/components/elements/EmptyState";

const Table = dynamic(() => import("@/components/charts/Table"), { ssr: false });
const DepositedVsValueLineChart = dynamic(() => import("@/components/charts/DepositedVsValueLineChart"), { ssr: false });
const DepositedVsValueBarChart = dynamic(() => import("@/components/charts/DepositedVsValueBarChart"), { ssr: false });

// a savings account is listed without Profit
const moneyOrDash = (value: number | null) => value === null ? "—" : currencyFormat(value);

export default function Investments() {
  const [selectedWalletIdx, setSelectedWalletIdx] = useState(0);
  const [selectedInvestmentId, setSelectedInvestmentId] = useState<string | undefined>(undefined);
  const [isEventModalOpen, setIsEventModalOpen] = useState(false);

  const { wallets } = useWallets();
  const selectedWallet = wallets?.wallets[selectedWalletIdx] ?? "";

  const {
    isFetchingInvIndicators,
    indicators,
    isFetchingInvTypeDistribution,
    invTypeDistribution,
    isFetchingWalletsDistribution,
    walletsDistribution,
    investmentsInWallet,
    isFetchingInvestmentsInWallet,
    walletProfit,
    isFetchingWalletProfit,
    timeWeightedReturn,
    isFetchingTimeWeightedReturn,
    investmentTypeDistributionPerWallet,
    investmentTransactions,
    isFetchingInvestmentTransactions,
    isFetchingDepositedVsValue,
    depositedVsValue,
    isFetchingDepositedVsValuePerWallet,
    depositedVsValuePerWallet,
    isFetchingDepositedVsValueHistory,
    depositedVsValueHistory,
    depositedVsValueHistoryPerWallet,
    depositedVsValueHistoryByTypePerWallet,
  } = useInvestmentsData(selectedWallet, selectedInvestmentId);

  const formattedTotalInvestments = currencyFormat(indicators?.totalInvestments);

  const [invTypeDistributionTable, setSavingsDistributionTable] = useState<TableData>({ data: [], hasHeader: false, boldLastRow: false, currencyColumnIdx: -1, colorsColumnIdx: -1})
  const [invTypeDistributionPie, setSavingsDistributionPie] = useState<PieChartData>({ data: [], labels: [] });
  
  useEffect(() => {
    function prepareDataForSavingsDistributionTable() {
      if (!invTypeDistribution || !invTypeDistribution.data) return;
      const savingsTable: TableData = { data: [], hasHeader: false, boldLastRow: true, currencyColumnIdx: 3, colorsColumnIdx: 2};
      invTypeDistribution.data.forEach(value => {
        savingsTable.data.push([value.type, value.total.toString(), percentage(value.percentage)]);
      });
      savingsTable.data.push(['Total', indicators === undefined ? '0' : indicators.totalInvestments.toString(), '']);
      setSavingsDistributionTable(savingsTable);
    }
    function prepareDataForSavingsDistributionPieChart() {
      if (!invTypeDistribution || !invTypeDistribution.data) return;
      const tempPieData: PieChartData = { data: [], labels: [] };
      invTypeDistribution.data.forEach(value => {
        tempPieData.labels.push(value.type);
        tempPieData.data.push(value.total);
      });
      setSavingsDistributionPie(tempPieData);
    }
    if (invTypeDistribution && invTypeDistribution.data && invTypeDistribution.data.length > 0 && !isFetchingInvTypeDistribution ) {
      prepareDataForSavingsDistributionTable();
      prepareDataForSavingsDistributionPieChart();
    }
  }, [invTypeDistribution, isFetchingInvTypeDistribution, indicators])

  const [walletsDistributionTable, setWalletsDistributionTable] = useState<TableData>({ data: [], hasHeader: false, boldLastRow: false, currencyColumnIdx: -1, colorsColumnIdx: -1})
  const [walletsDistributionPie, setWalletsDistributionPie] = useState<PieChartData>({ data: [], labels: [] });
  
  useEffect(() => {
    function prepareDataForWalletsDistributionTable() {
      if (!walletsDistribution || !walletsDistribution.data) return;
      const walletsTable: TableData = { data: [], hasHeader: false, boldLastRow: true, currencyColumnIdx: 3, colorsColumnIdx: 2};
      let totalFromWallets = 0;
      walletsDistribution.data.forEach(value => {
        walletsTable.data.push([walletName(value.wallet), value.total.toString(), percentage(value.percentage)]);
        totalFromWallets += value.total;
      });
      walletsTable.data.push(['Total', totalFromWallets.toString(), '']);
      setWalletsDistributionTable(walletsTable);
    }
    function prepareDataForWalletsDistributionPieChart() {
      if (!walletsDistribution || !walletsDistribution.data) return;
      const tempPieData: PieChartData = { data: [], labels: [] };
      walletsDistribution.data.forEach(value => {
        tempPieData.labels.push(walletName(value.wallet));
        tempPieData.data.push(value.total);
      });
      setWalletsDistributionPie(tempPieData);
    }
    if (walletsDistribution && walletsDistribution.data && walletsDistribution.data.length > 0 && !isFetchingWalletsDistribution ) {
      prepareDataForWalletsDistributionTable();
      prepareDataForWalletsDistributionPieChart();
    }
  }, [walletsDistribution, isFetchingWalletsDistribution])

  const investmentsTableData = useMemo<TableData>(() => {
    const profitRow = (label: string, figures: ProfitFigures) => [
      label, "", "",
      currencyFormat(figures.deposited), currencyFormat(figures.value), currencyFormat(figures.profit),
      profitPercentageOrDash(figures.profitPercentage),
    ];
    return {
      hasHeader: true,
      // the last row is the wallet total, once it is loaded
      boldLastRow: !!walletProfit,
      colorsColumnIdx: -1,
      data: [
        ["Name", "Type", "Subtype", "Deposited", "Current Value", "Profit", "Profit %"],
        ...(investmentsInWallet ?? []).map(inv => [
          inv.name, inv.investmentType, inv.subtype,
          moneyOrDash(inv.deposited), currencyFormat(inv.balance), moneyOrDash(inv.profit), profitPercentageOrDash(inv.profitPercentage),
        ]),
        ...(walletProfit?.closed ? [profitRow("Closed investments", walletProfit.closed)] : []),
        ...(walletProfit ? [profitRow("Total", walletProfit.total)] : []),
      ],
      currencyColumnIdx: -1
    };
  }, [investmentsInWallet, walletProfit]);

  // the closed investments and total rows have an empty id, so that clicking them selects nothing
  const investmentsRowIds = useMemo(() => [
    ...(investmentsInWallet ?? []).map(inv => inv.id),
    ...(walletProfit?.closed ? [""] : []),
    ...(walletProfit ? [""] : []),
  ], [investmentsInWallet, walletProfit]);

  const selectedInvestment = useMemo(
    () => investmentsInWallet?.find(inv => inv.id === selectedInvestmentId),
    [investmentsInWallet, selectedInvestmentId]
  );

  const isGold = selectedInvestment?.subtype === 'gold';

  const invTypeDistPerWalletPie = useMemo<PieChartData>(() => {
    if (!investmentTypeDistributionPerWallet || !investmentTypeDistributionPerWallet.data || !investmentTypeDistributionPerWallet.data.length || !selectedWallet) return { data: [], labels: [] };
    const filtered = investmentTypeDistributionPerWallet.data.filter((item: InvestmentTypesDistributionPerWalletItem) => item.wallet === selectedWallet);
    return {
      labels: filtered.map((item) => item.type),
      data: filtered.map((item) => item.total)
    };
  }, [investmentTypeDistributionPerWallet, selectedWallet]);

  const invTypeDistPerWalletTable = useMemo<TableData>(() => {
    if (!investmentTypeDistributionPerWallet || !investmentTypeDistributionPerWallet.data || !investmentTypeDistributionPerWallet.data.length || !selectedWallet) return { data: [], hasHeader: true, boldLastRow: false, currencyColumnIdx: -1, colorsColumnIdx: -1 };
    const filtered = investmentTypeDistributionPerWallet.data.filter((item: InvestmentTypesDistributionPerWalletItem) => item.wallet === selectedWallet);
    return {
      hasHeader: true,
      boldLastRow: false,
      currencyColumnIdx: -1,
      colorsColumnIdx: -1,
      data: [
        ["Type", "Total", "Percentage"],
        ...filtered.map((item) => [item.type, currencyFormat(item.total), percentage(item.percentage)])
      ]
    };
  }, [investmentTypeDistributionPerWallet, selectedWallet]);

  const formatPrice = useCallback((value?: number | null) => {
    if (value === null || value === undefined) return '';
    return value.toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 4 });
  }, []);

  const formatUnits = useCallback((value?: number | null) => {
    if (value === null || value === undefined) return '';
    const formatted = value.toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 4 });
    if (value >= 1000 && value < 10000) {
      return formatted.replace(/\u00A0/g, ' ');
    }
    return formatted;
  }, []);

  const transactionsTableData = useMemo(() => ([
    ["Date", "Event Type", isGold ? "Weight (g)" : "Units", isGold ? "Price/g (PLN)" : "Price/Unit", "Total Value", "Balance", "Comment"],
    ...((investmentTransactions ?? []).map(t => [
      t.occuredAt,
      t.eventType,
      formatUnits(t.unitsCount),
      formatPrice(t.pricePerUnit),
      formatPrice(t.totalValue),
      formatPrice(t.balance),
      t.comment ?? ''
    ]))
  ]), [investmentTransactions, isGold, formatPrice, formatUnits]);

  const canSelectedInvestmentAcceptEvents = useMemo(() => {
    if (!selectedInvestment) return false;
    return ["ETF", "treasury_bonds", "gold"].includes(selectedInvestment.subtype);
  }, [selectedInvestment]);

  useEffect(() => {
    if (!canSelectedInvestmentAcceptEvents && isEventModalOpen) {
      setIsEventModalOpen(false);
    }
  }, [canSelectedInvestmentAcceptEvents, isEventModalOpen]);

  // Derived: deposited vs value history series keyed by type (for line chart)
  const depositedVsValueHistorySeries = useMemo(() => {
    if (!depositedVsValueHistory || !depositedVsValueHistory.types) return {};
    return depositedVsValueHistory.types;
  }, [depositedVsValueHistory]);

  // Derived: overall Profit indicator (total value - total deposited, all time)
  const overallProfit = useMemo(() => {
    const total = depositedVsValueHistory?.types?.["total"];
    if (!total || total.deposited.length === 0) return null;
    const lastDeposited = total.deposited[total.deposited.length - 1];
    const lastValue = total.value[total.value.length - 1];
    // no share of Deposited can be taken when it is zero or negative
    if (lastDeposited <= 0) return null;
    const profitAmt = lastValue - lastDeposited;
    const profitPct = (profitAmt / lastDeposited) * 100;
    return { amount: profitAmt, pct: profitPct };
  }, [depositedVsValueHistory]);

  // Derived: year-to-year Profit indicator (market profit only, excluding new deposits in the period)
  const yearToYearProfit = useMemo(() => {
    const total = depositedVsValueHistory?.types?.["total"];
    const dates = depositedVsValueHistory?.dates;
    if (!total || !dates || dates.length < 2) return null;
    const lastDate = dates[dates.length - 1];
    const [lastYear, lastMonth] = lastDate.split("-").map(Number);
    const targetYear = lastYear - 1;
    const targetMonth = lastMonth;
    const targetLabel = `${targetYear}-${String(targetMonth).padStart(2, "0")}`;
    const targetIdx = dates.indexOf(targetLabel);
    if (targetIdx === -1) return null;
    const valueNow = total.value[total.value.length - 1];
    const valueThen = total.value[targetIdx];
    const depositedNow = total.deposited[total.deposited.length - 1];
    const depositedThen = total.deposited[targetIdx];
    if (valueThen === 0) return null;
    // Subtract new deposits made in the period so only market profit is shown
    const newDeposits = depositedNow - depositedThen;
    const profitAmt = (valueNow - valueThen) - newDeposits;
    const profitPct = (profitAmt / valueThen) * 100;
    return { amount: profitAmt, pct: profitPct };
  }, [depositedVsValueHistory]);

  // Derived: deposited vs value table by type
  const depositedVsValueTableData = useMemo<TableData>(() => {
    if (!depositedVsValue || depositedVsValue.length === 0) return { data: [], hasHeader: true, boldLastRow: true, currencyColumnIdx: -1, colorsColumnIdx: -1 };
    const rows: string[][] = [
      ["Type", "Deposited", "Current Value", "Profit", "Profit %"],
      ...depositedVsValue.map(item => [
        item.type,
        currencyFormat(item.deposited),
        currencyFormat(item.value),
        currencyFormat(item.value - item.deposited),
        profitPercentage(item.deposited, item.value - item.deposited),
      ]),
    ];
    const totalDeposited = depositedVsValue.reduce((s, i) => s + i.deposited, 0);
    const totalValue = depositedVsValue.reduce((s, i) => s + i.value, 0);
    rows.push(["Total", currencyFormat(totalDeposited), currencyFormat(totalValue), currencyFormat(totalValue - totalDeposited), profitPercentage(totalDeposited, totalValue - totalDeposited)]);
    return { data: rows, hasHeader: true, boldLastRow: true, currencyColumnIdx: -1, colorsColumnIdx: -1 };
  }, [depositedVsValue]);

  // Derived: deposited vs value table by wallet
  const depositedVsValuePerWalletTableData = useMemo<TableData>(() => {
    if (!depositedVsValuePerWallet || depositedVsValuePerWallet.length === 0) return { data: [], hasHeader: true, boldLastRow: true, currencyColumnIdx: -1, colorsColumnIdx: -1 };
    const rows: string[][] = [
      ["Wallet", "Deposited", "Current Value", "Profit", "Profit %"],
      ...depositedVsValuePerWallet.map(item => [
        walletName(item.wallet),
        currencyFormat(item.deposited),
        currencyFormat(item.value),
        currencyFormat(item.value - item.deposited),
        profitPercentage(item.deposited, item.value - item.deposited),
      ]),
    ];
    const totalDeposited = depositedVsValuePerWallet.reduce((s, i) => s + i.deposited, 0);
    const totalValue = depositedVsValuePerWallet.reduce((s, i) => s + i.value, 0);
    rows.push(["Total", currencyFormat(totalDeposited), currencyFormat(totalValue), currencyFormat(totalValue - totalDeposited), profitPercentage(totalDeposited, totalValue - totalDeposited)]);
    return { data: rows, hasHeader: true, boldLastRow: true, currencyColumnIdx: -1, colorsColumnIdx: -1 };
  }, [depositedVsValuePerWallet]);

  function changeTab(index: number): ReactNode {
    setSelectedWalletIdx(index);
    const walletName = wallets?.wallets[index] ?? "Unknown Wallet";
    return renderTabContent(walletName);
  }

  const renderTabContent = useCallback((walletName: string) => {
    // Per-wallet history series: each investment type + total for the selected wallet
    const walletTypeSeries = depositedVsValueHistoryByTypePerWallet?.wallets?.[walletName] ?? {};
    const walletHistoryDates = depositedVsValueHistoryByTypePerWallet?.dates ?? [];

    return (
      <div className="mainContainer">
        <div className="gridItem">
          <Indicator
            headline="Time-weighted return (all time)"
            text={profitPercentageOrDash(timeWeightedReturn?.wallets?.[walletName] ?? null)}
            isFetching={isFetchingTimeWeightedReturn}
          />
        </div>
        <div className="gridItem span4Columns">
          <TileHeader headline="Investments" subHeadline={`Active investments in the '${walletName}' wallet with their Profit. The total covers every investment of the wallet, but not savings accounts.`} />
          {isFetchingInvestmentsInWallet || isFetchingWalletProfit ? <Loader /> :
            <Table data={investmentsTableData.data}
              hasHeader={investmentsTableData.hasHeader}
              boldLastRow={investmentsTableData.boldLastRow}
              currencyColumnIdx={investmentsTableData.currencyColumnIdx}
              colorsColumnIdx={investmentsTableData.colorsColumnIdx}
              rowIds={investmentsRowIds}
              onRowClick={id => { if (id !== "") setSelectedInvestmentId(id); }}
            />
          }
        </div>
        <div className="gridItem span2Columns">
          <DiversificationSection
            headline="Diversification"
            subHeadline="Wallet composition by asset type"
            pieData={invTypeDistPerWalletPie}
            tableData={invTypeDistPerWalletTable}
            isLoading={isFetchingInvestmentsInWallet}
          />
        </div>
        <div className="gridItem span2Columns">
          <TileHeader headline="History" subHeadline="Deposited vs market value over time for this wallet." />
          {walletHistoryDates.length > 0
            ? <DepositedVsValueLineChart dates={walletHistoryDates} series={walletTypeSeries} />
            : <EmptyState />}
        </div>
        <div className="gridItem span4Columns">
          <TileHeader
            headline="Transactions"
            subHeadline={`Log of all transactions for the selected investment${selectedInvestmentId ? `: ${selectedInvestment?.name ?? ''}` : ''}.`}
            headlineElement={canSelectedInvestmentAcceptEvents ? (
              <Button onClick={() => setIsEventModalOpen(true)}>Add Transaction</Button>
            ) : undefined}
          />
          {isFetchingInvestmentTransactions ? <Loader /> :
            <Table 
              hasHeader 
              style={{ width: "90%" }} 
              boldLastRow={false} 
              currencyColumnIdx={-1} 
              colorsColumnIdx={-1}
              data={transactionsTableData}
            />
          }
        </div>
      </div>
    );
  }, [
    investmentsTableData, isFetchingInvestmentsInWallet, invTypeDistPerWalletPie, invTypeDistPerWalletTable,
    investmentsRowIds, selectedInvestmentId, selectedInvestment, transactionsTableData, isFetchingInvestmentTransactions,
    isFetchingWalletProfit, depositedVsValueHistoryByTypePerWallet, timeWeightedReturn, isFetchingTimeWeightedReturn,
  ]);

  return (
    <main className="mainContainer">
      <div className="gridItem span4Columns">
        <h1>Investments</h1>
        <p>View a summary of all your investments—bonds, ETFs, stocks, gold, savings accounts, and wallets—in one place.</p>
      </div>

      <div className="gridItem">
        <Indicator
          headline="Total Investments"
          text={formattedTotalInvestments}
          isFetching={isFetchingInvIndicators}
        />
      </div>
      <div className="gridItem">
        <Indicator
          headline="Total Profit (all time)"
          text={overallProfit ? `${currencyFormat(overallProfit.amount)} (${overallProfit.pct.toFixed(1)}%)` : "no data"}
          textColor={overallProfit ? (overallProfit.amount >= 0 ? "#659B5E" : "#ED6B53") : undefined}
        />
      </div>
      <div className="gridItem">
        <Indicator
          headline="Total Profit (year-to-year)"
          text={yearToYearProfit ? `${currencyFormat(yearToYearProfit.amount)} (${yearToYearProfit.pct.toFixed(1)}%)` : "no data"}
          textColor={yearToYearProfit ? (yearToYearProfit.amount >= 0 ? "#659B5E" : "#ED6B53") : undefined}
        />
      </div>
      <div className="gridItem">
        <Indicator headline="Investments vs inflation" text="no data" textColor="#ED6B53" />
      </div>
      <div className="gridItem">
        <Indicator
          headline="Time-weighted return (all time)"
          text={profitPercentageOrDash(timeWeightedReturn?.overall ?? null)}
          isFetching={isFetchingTimeWeightedReturn}
        />
      </div>

      <div className="gridItem span2Columns">
        <TileHeader headline="Diversification" subHeadline="The diversification of a portfolio across all investment types." />
        <div className={styles.horizontalAlignment}>
        {isFetchingInvTypeDistribution ? 
            <Loader /> : 
            <>
              <PieChart input={invTypeDistributionPie} />
              <Table data={invTypeDistributionTable.data} 
                boldLastRow={invTypeDistributionTable.boldLastRow} 
                currencyColumnIdx={invTypeDistributionTable.currencyColumnIdx} 
                colorsColumnIdx={invTypeDistributionTable.colorsColumnIdx}
              />
          </>}
        </div>
      </div>
      <div className="gridItem span2Columns">
        <DiversificationSection
            headline="Wallets"
            subHeadline="Displays the distribution of funds across investment wallets."
            pieData={walletsDistributionPie}
            tableData={walletsDistributionTable}
            isLoading={isFetchingWalletsDistribution}
          />
      </div>

      <div className="gridItem span4Columns">
        <TileHeader headline="Investments History" subHeadline="Deposited vs market value over time, by investment type." />
        {isFetchingDepositedVsValueHistory
          ? <Loader />
          : depositedVsValueHistory && depositedVsValueHistory.dates.length > 0
            ? <DepositedVsValueLineChart dates={depositedVsValueHistory.dates} series={depositedVsValueHistorySeries} />
            : <EmptyState />}
      </div>

      <div className="gridItem span2Columns">
        <TileHeader headline="Profit by Type" subHeadline="Deposited vs current market value for each investment type." />
        {isFetchingDepositedVsValue
          ? <Loader />
          : <Table data={depositedVsValueTableData.data} hasHeader boldLastRow currencyColumnIdx={-1} colorsColumnIdx={-1} />}
      </div>

      <div className="gridItem span2Columns">
        <TileHeader headline="Profit by Wallet" subHeadline="Deposited vs current market value across all wallets." />
        {isFetchingDepositedVsValuePerWallet
          ? <Loader />
          : <Table data={depositedVsValuePerWalletTableData.data} hasHeader boldLastRow currencyColumnIdx={-1} colorsColumnIdx={-1} />}
      </div>

      <div className="gridItem span4Columns">
        <TileHeader headline="Wallets" subHeadline="💼 Shows investments by wallet, with insights, composition, history, and recent operations." />
      </div>

      <div className="gridItem span4Columns">
        <TabList
          labels={wallets?.wallets ?? []}
          tabContent={(_idx) => changeTab(_idx)}
        />
      </div>

      <InvestmentEventModal
        isOpen={isEventModalOpen}
        onClose={() => setIsEventModalOpen(false)}
        selectedStream={canSelectedInvestmentAcceptEvents ? selectedInvestment : undefined}
        onEventCreated={() => {
          window.location.reload();
        }}
      />
    </main>
  );
}
