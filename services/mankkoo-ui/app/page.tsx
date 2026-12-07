"use client";

import styles from "./page.module.css";

import dynamic from 'next/dynamic';
import Link from "next/link";

import BarChart from "@/components/charts/Bar";
import Indicator from "@/components/elements/Indicator";
import PieChart from "@/components/charts/Piechart";
import TileHeader from "@/components/elements/TileHeader";
import SubHeadline from "@/components/elements/SubHeadline";

import { MainIndicatorsResponse, SavingsDistribution, TotalHistory, MonthlyIncome } from "@/api/MainPageResponses";
import { DepositedVsValueHistory } from "@/api/InvestmentsPageResponses";

import { currencyFormat, percentage } from "@/utils/Formatter";

import { useGetHttp } from '@/hooks/useHttp';
import { PieChartData } from "@/components/charts/Piechart";
import { TableData } from "@/components/charts/Table";
import { useEffect, useState } from "react";
import Loader from "@/components/elements/Loader";
import EmptyState from "@/components/elements/EmptyState";


const LineChart = dynamic(() => import('@/components/charts/Line'), {
  ssr: false, // Disable server-side rendering, more info: https://nextjs.org/docs/messages/react-hydration-error
});

const DepositedVsValueLineChart = dynamic(() => import('@/components/charts/DepositedVsValueLineChart'), { ssr: false });

const Table = dynamic(() => import('@/components/charts/Table'), {
  ssr: false, // Disable server-side rendering, more info: https://nextjs.org/docs/messages/react-hydration-error
});

export default function Home() {

  const {
    isFetching: isFetchingMainIndicators,
    fetchedData: indicators,
  } = useGetHttp<MainIndicatorsResponse>('/main/indicators');
  const formattedSavings = currencyFormat(indicators?.savings);

  const {
    isFetching: isFetchingSavingsDistribution,
    fetchedData: savingsDistribution,
  } = useGetHttp<SavingsDistribution[]>('/main/savings-distribution');
  
  const {
    isFetching: isFetchingTotalHistory,
    fetchedData: totalHistory,
  } = useGetHttp<TotalHistory>('/main/total-history');

  const {
    isFetching: isFetchingMonthlyIncome,
    fetchedData: monthlyIncome,
  } = useGetHttp<MonthlyIncome>('/main/monthly-profits');

  const {
    isFetching: isFetchingDepositedVsValueHistory,
    fetchedData: depositedVsValueHistory,
  } = useGetHttp<DepositedVsValueHistory>('/investments/deposited-vs-value/history');
  

  
  const [savingsDistributionTable, setSavingsDistributionTable] = useState<TableData>({ data: [], hasHeader: false, boldLastRow: false, currencyColumnIdx: -1, colorsColumnIdx: -1})
  const [savingsDistributionPie, setSavingsDistributionPie] = useState<PieChartData>({ data: [], labels: [] });

  useEffect(() => {

    function prepareDataForSavingsDistributionTable() {
        const savingsTable: TableData = { data: [], hasHeader: false, boldLastRow: true, currencyColumnIdx: 3, colorsColumnIdx: 2};
        
        savingsDistribution?.forEach(value => {
          savingsTable.data.push([value.type, value.total.toString(), percentage(value.percentage)]);
        });
  
        savingsTable.data.push(['Total', indicators === undefined ? '0' : indicators.savings.toString(), '']);
        setSavingsDistributionTable(savingsTable);
    }

    function prepareDataForSavingsDistributionPieChart() {
      const tempPieData: PieChartData = { data: [], labels: [] };
      
      savingsDistribution?.forEach(value => {
        tempPieData.labels.push(value.type);
        tempPieData.data.push(value.total);
      });
      setSavingsDistributionPie(tempPieData);
    }

    if (savingsDistribution !== undefined && savingsDistribution.length > 0 && !isFetchingSavingsDistribution ) {
      prepareDataForSavingsDistributionTable();
      prepareDataForSavingsDistributionPieChart();
    }
    
  }, [savingsDistribution, isFetchingSavingsDistribution, indicators])
  


  return (
    <main className="mainContainer">
      <div className="gridItem span4Columns">
        <h1>Finance Overview</h1>
        <p>A detailed overview of your personal finances, summarizing current wealth, presenting historical data, and highlighting key trends.</p>
      </div>
      
      <div className="gridItem span4Columns">
        <h2>Current Indicators</h2>
      </div>
      
      
      <div className="gridItem">
        <Indicator headline="Net Worth" text="no data" />
      </div>
      <div className="gridItem">
        <Indicator headline="Savings" text={formattedSavings} isFetching={isFetchingMainIndicators}/>
      </div>
      <div className="gridItem">
        <Indicator headline="Last Month Income" text={currencyFormat(indicators?.lastMonthIncome)} textColor="#659B5E" isFetching={isFetchingMainIndicators}/>
      </div>
      <div className="gridItem">
        <Indicator headline="Last Month Spendings" text="no data" textColor="#ED6B53" />
      </div>

      <div className="gridItem span2Columns">
        <TileHeader headline="Total Net Worth" subHeadline="Includes estimated real estate value, total retirement funds, and all financial assets (accounts and investments)." />
        <EmptyState />
      </div>

      <div className="gridItem span2Columns span2Rows">
        <TileHeader headline="Financial Fortress" subHeadline={<>Based on a book <Link href="https://finansowaforteca.pl/">Finansowa Forteca by Marcin Iwuć</Link>.</>} />
        <EmptyState />
      </div>

      <div className="gridItem span2Columns">
        <TileHeader headline="Financial Savings" subHeadline="Total wealth held in bank accounts and liquid assets (excluding real estate and retirement funds)." />
        <div className={styles.horizontalAlignment}>
          {isFetchingSavingsDistribution ? 
            <Loader /> : 
            <>
              <Table data={savingsDistributionTable.data} 
                boldLastRow={savingsDistributionTable.boldLastRow} 
                currencyColumnIdx={savingsDistributionTable.currencyColumnIdx} 
                colorsColumnIdx={savingsDistributionTable.colorsColumnIdx}
              />
              <PieChart input={savingsDistributionPie} size={1.5}/>
          </>}
        </div>
      </div>


      <div className="gridItem span4Columns">
        <h2>History</h2>
      </div>

      <div className="gridItem span4Columns">
        <TileHeader headline="Total Net Worth" subHeadline="Includes estimated real estate value, total retirement funds, and all financial assets (accounts and investments)."/>
        <EmptyState />
      </div>

      <div className="gridItem span2Columns">
        <div className={styles.verticalAlignment}>
          <SubHeadline text="Total Net Worth Distribution per each month" />
          <EmptyState />
        </div>
      </div>
      <div className="gridItem span2Columns">
        <div className={styles.verticalAlignment}>
          <SubHeadline text="Income per each month by comparing value from the previous year for the same month" />
          {isFetchingMonthlyIncome ?
            <Loader /> :
            <BarChart x={monthlyIncome?.date} y={monthlyIncome?.total} seriesName="Monthly Income" />}
        </div>
      </div>

      <div className="gridItem span2Columns">
        <TileHeader headline="Financial Savings" subHeadline="💸 Entire wealth located on bank accounts and easy to sell assets."/>
        {isFetchingTotalHistory ? 
            <Loader height={600}/> : 
            <LineChart x={totalHistory?.date} y={totalHistory?.total} seriesName="Savings History"/>}
        
      </div>
      <div className="gridItem span2Columns">
        <TileHeader headline="Real-estate Value" subHeadline="🏠 Historical value of all real-estates (including the ones for investments and not)."/>
        <EmptyState />
      </div>

      <div className="gridItem span2Columns">
        <TileHeader headline="Investments" subHeadline="💸 Total invested vs current market value of all investments."/>
        {isFetchingDepositedVsValueHistory
          ? <Loader height={600}/>
          : depositedVsValueHistory && depositedVsValueHistory.dates.length > 0 && depositedVsValueHistory.types["total"]
            ? <DepositedVsValueLineChart
                dates={depositedVsValueHistory.dates}
                series={{ total: depositedVsValueHistory.types["total"] }}
                hideToggle
                height="600px"
              />
            : <EmptyState />}
      </div>
      <div className="gridItem span2Columns">
        <TileHeader headline="Retirement" subHeadline="👴Cumultive resources collected for a retirement."/>
        <EmptyState />
      </div>
    </main>
  );
}

